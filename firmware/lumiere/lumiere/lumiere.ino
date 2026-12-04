// Module lumière — carte ESP32-C3 (prototype : ESP32-C3 SuperMini).
// Protocole : firmware/lumiere/PROTOCOLE.md ; implémentation de référence : protocole/lumiere_proto.py.
//
// Deux transports, même charge utile :
//  - bus d'accessoires de la base (port 2) : UART 115 200 bauds, COBS + CRC-16/CCITT-FALSE ;
//  - BLE direct (kit Starter sans base) si LUMIERE_BLE vaut 1.
//
// Pilotage sans scintillement : aucune LED n'est hachée.
//  - D1, D2 (corniches) : drivers abaisseurs à courant constant AL8860, consigne analogique sur CTRL
//    (PWM 20 kHz filtrée par deux cellules RC, puis diviseur vers 0-2,5 V) ;
//  - spots : un seul driver AL8860 commun (consigne SPOT_LEVEL), aiguillé vers un spot par un MOSFET
//    côté masse commandé par un expandeur PCA9555. Un seul spot allumé à la fois.
//
// Ce fichier n'a pas encore été compilé ni essayé sur carte (cœur Arduino ESP32 3.x, NimBLE-Arduino 2.x).

#include <Arduino.h>
#include <Wire.h>

#ifndef LUMIERE_BLE
#define LUMIERE_BLE 1
#endif
#if LUMIERE_BLE
#include <NimBLEDevice.h>
#endif

// ---------- brochage (ESP32-C3 SuperMini) ----------
static const int PIN_BUS_RX = 20, PIN_BUS_TX = 21;
static const int PIN_SDA = 8, PIN_SCL = 9;
static const int PIN_D1 = 3, PIN_D2 = 4, PIN_SPOT_LEVEL = 5;
static const int PIN_NTC = 0;        // ADC1_CH0, NTC 10 k / 10 k vers 3,3 V
static const int PIN_LED_ETAT = 10;
static const uint8_t PCA9555_ADDR = 0x20;

static const uint32_t PWM_FREQ = 20000;
static const uint8_t PWM_BITS = 10;
static const uint32_t T_STABLE_MS = 20;      // filtre RC (2 x 1 ms) + démarrage progressif du driver
static const uint32_t DUREE_MAX_DEFAUT_S = 120;
static const float T_DERATE_C = 60.0f, T_COUPURE_C = 70.0f;

// ---------- protocole ----------
enum : uint8_t { ANNONCE = 0x01, GET_CONFIG = 0x10, SET_SCENE = 0x11, OFF = 0x12, GET_ETAT = 0x13,
                 CONFIG = 0x90, ETAT = 0x93, ERREUR = 0x9F };
enum : uint8_t { F_STABLE = 0x01, F_THERMIQUE = 0x02, F_CHIEN = 0x04, F_DEFAUT = 0x08 };
enum : uint8_t { E_TRAME = 1, E_SOURCE = 2, E_PLUSIEURS_SPOTS = 3, E_NIVEAU = 4, E_THERMIQUE = 5 };

enum TypeSource : uint8_t { DIFFUS, SPOT, DEPORTE };
struct Source { const char *id; TypeSource type; int8_t canal; uint16_t imax_mA; };

// Index = numéro de source dans les trames. D3 est sur la carte du module bras (DEPORTE).
static const Source SOURCES[] = {
  {"D1", DIFFUS, PIN_D1, 200}, {"D2", DIFFUS, PIN_D2, 200}, {"D3", DEPORTE, -1, 150},
  {"B1", SPOT, 0, 700}, {"B2", SPOT, 1, 700}, {"B3", SPOT, 2, 700}, {"C1", SPOT, 3, 700},
  {"C2", SPOT, 4, 700}, {"M1", SPOT, 5, 700}, {"R1", SPOT, 6, 700}, {"R2", SPOT, 7, 700},
  {"R3", SPOT, 8, 700}, {"R4", SPOT, 9, 700},
};
static const uint8_t N_SOURCES = sizeof(SOURCES) / sizeof(SOURCES[0]);

static const char CONFIG_JSON[] =
  "{\"format\":\"photo-to-cad/lumiere-sources@1\",\"taille\":\"M\",\"index\":[\"D1\",\"D2\",\"D3\",\"B1\",\"B2\","
  "\"B3\",\"C1\",\"C2\",\"M1\",\"R1\",\"R2\",\"R3\",\"R4\"],\"spots_simultanes\":1,"
  "\"calibration\":\"nvs:lumiere/calib.json\"}";

static uint16_t consigne[N_SOURCES];   // niveau demandé, 0..1000
static uint16_t niveau[N_SOURCES];     // niveau appliqué (après limitation thermique)
static uint8_t seqScene = 0, flags = 0;
static uint32_t tChangement = 0, tDerniereCommande = 0, dureeMaxMs = DUREE_MAX_DEFAUT_S * 1000;
static int8_t spotActif = -1;
static float temperatureC = 25.0f;

// ---------- CRC, COBS ----------
static uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  while (n--) {
    c ^= (uint16_t)(*d++) << 8;
    for (int i = 0; i < 8; i++) c = (c & 0x8000) ? (c << 1) ^ 0x1021 : (c << 1);
  }
  return c;
}

static size_t cobsEncode(const uint8_t *in, size_t n, uint8_t *out) {
  size_t o = 1, codeIdx = 0; uint8_t code = 1;
  for (size_t i = 0; i < n; i++) {
    if (in[i] == 0) { out[codeIdx] = code; codeIdx = o++; code = 1; }
    else { out[o++] = in[i]; if (++code == 0xFF) { out[codeIdx] = code; codeIdx = o++; code = 1; } }
  }
  out[codeIdx] = code;
  return o;
}

static size_t cobsDecode(const uint8_t *in, size_t n, uint8_t *out) {
  size_t i = 0, o = 0;
  while (i < n) {
    uint8_t code = in[i++];
    if (code == 0) return 0;
    for (uint8_t k = 1; k < code && i < n; k++) out[o++] = in[i++];
    if (code < 0xFF && i < n) out[o++] = 0;
  }
  return o;
}

// ---------- émission ----------
#if LUMIERE_BLE
static NimBLECharacteristic *chEtat = nullptr, *chConfig = nullptr;
#endif

static void emettre(const uint8_t *charge, size_t n) {
  uint8_t brut[300], enc[310];
  if (n + 2 > sizeof(brut)) return;
  memcpy(brut, charge, n);
  uint16_t c = crc16(charge, n);
  brut[n] = c & 0xFF; brut[n + 1] = c >> 8;
  size_t m = cobsEncode(brut, n + 2, enc);
  enc[m++] = 0;
  Serial1.write(enc, m);
#if LUMIERE_BLE
  if (chEtat && (charge[0] == ETAT || charge[0] == ERREUR)) { chEtat->setValue(charge, n); chEtat->notify(); }
#endif
}

static void erreur(uint8_t seq, uint8_t code) { uint8_t t[3] = {ERREUR, seq, code}; emettre(t, 3); }

static void envoyerEtat(uint8_t seq) {
  uint8_t t[8 + 5 * N_SOURCES + 2]; size_t n = 0;
  bool stable = millis() - tChangement >= T_STABLE_MS;
  uint8_t f = flags | (stable ? F_STABLE : 0);
  uint32_t ms = millis(); int16_t temp = (int16_t)(temperatureC * 10);
  t[n++] = ETAT; t[n++] = seq; t[n++] = f;
  memcpy(t + n, &ms, 4); n += 4; memcpy(t + n, &temp, 2); n += 2;
  size_t posN = n++; uint8_t k = 0;
  for (uint8_t i = 0; i < N_SOURCES; i++) {
    if (!niveau[i]) continue;
    uint16_t ma = (uint32_t)SOURCES[i].imax_mA * niveau[i] / 1000;
    t[n++] = i; memcpy(t + n, &niveau[i], 2); n += 2; memcpy(t + n, &ma, 2); n += 2; k++;
  }
  t[posN] = k;
  emettre(t, n);
}

static void annoncer() {
  uint16_t p = 120;  // 12,0 W crête
  uint8_t t[9] = {ANNONCE, 0, 0x02, 0, 1, 0, (uint8_t)(p & 0xFF), (uint8_t)(p >> 8), N_SOURCES};
  emettre(t, sizeof(t));
}

static void envoyerConfig(uint8_t seq, uint16_t offset) {
  const uint16_t total = sizeof(CONFIG_JSON) - 1, bloc = 200;
  if (offset > total) { erreur(seq, E_TRAME); return; }
  uint16_t n = min<uint16_t>(bloc, total - offset);
  uint8_t t[6 + bloc];
  t[0] = CONFIG; t[1] = seq; memcpy(t + 2, &offset, 2); memcpy(t + 4, &total, 2);
  memcpy(t + 6, CONFIG_JSON + offset, n);
  emettre(t, 6 + n);
}

// ---------- matériel ----------
static void pca9555Ecrire(uint16_t sorties) {
  Wire.beginTransmission(PCA9555_ADDR);
  Wire.write(0x02); Wire.write(sorties & 0xFF); Wire.write(sorties >> 8);
  Wire.endTransmission();
}

static uint32_t dutyPour(uint16_t niv) {
  // 0..1000 -> 0..2,5 V sur CTRL après diviseur 3,3 V -> 2,5 V ; sous 0,2 V l'AL8860 s'éteint
  return (uint32_t)niv * ((1 << PWM_BITS) - 1) / 1000;
}

static void appliquer(const uint16_t *cible) {
  if (cible != consigne) memcpy(consigne, cible, sizeof(consigne));
  // spots : extinction du driver commun avant tout changement d'aiguillage (évite la pointe de courant)
  int8_t nouveau = -1;
  for (uint8_t i = 0; i < N_SOURCES; i++) if (SOURCES[i].type == SPOT && cible[i]) nouveau = i;
  if (nouveau != spotActif) {
    ledcWrite(PIN_SPOT_LEVEL, 0);
    delay(2);
    pca9555Ecrire(nouveau >= 0 ? (1u << SOURCES[nouveau].canal) : 0);
    spotActif = nouveau;
  }
  float derate = (flags & F_THERMIQUE) ? 0.5f : 1.0f;
  ledcWrite(PIN_SPOT_LEVEL, nouveau >= 0 ? dutyPour(cible[nouveau] * derate) : 0);
  for (uint8_t i = 0; i < N_SOURCES; i++) {
    if (SOURCES[i].type == DIFFUS) ledcWrite(SOURCES[i].canal, dutyPour(cible[i]));
    niveau[i] = (SOURCES[i].type == SPOT) ? (uint16_t)(cible[i] * derate) : cible[i];
  }
  tChangement = millis();
}

static void toutEteindre() { uint16_t z[N_SOURCES] = {0}; appliquer(z); }

// ---------- traitement d'une trame ----------
static void traiter(const uint8_t *c, size_t n) {
  if (n < 2) return;
  uint8_t type = c[0], seq = c[1];
  tDerniereCommande = millis();
  flags &= ~F_CHIEN;
  switch (type) {
    case SET_SCENE: {
      if (n < 4 || n != 4 + 3 * (size_t)c[3]) { erreur(seq, E_TRAME); return; }
      uint16_t cible[N_SOURCES] = {0}; uint8_t nbSpots = 0;
      for (uint8_t k = 0; k < c[3]; k++) {
        uint8_t idx = c[4 + 3 * k]; uint16_t niv; memcpy(&niv, c + 5 + 3 * k, 2);
        if (idx >= N_SOURCES || SOURCES[idx].type == DEPORTE) { erreur(seq, E_SOURCE); return; }
        if (niv > 1000) { erreur(seq, E_NIVEAU); return; }
        if (SOURCES[idx].type == SPOT && niv) nbSpots++;
        cible[idx] = niv;
      }
      if (nbSpots > 1) { erreur(seq, E_PLUSIEURS_SPOTS); return; }
      if (temperatureC >= T_COUPURE_C && nbSpots) { erreur(seq, E_THERMIQUE); return; }
      dureeMaxMs = (c[2] ? c[2] : DUREE_MAX_DEFAUT_S) * 1000UL;
      seqScene = seq;
      appliquer(cible);
      envoyerEtat(seq);
      break;
    }
    case OFF: toutEteindre(); seqScene = seq; envoyerEtat(seq); break;
    case GET_ETAT: envoyerEtat(seqScene); break;
    case GET_CONFIG: { uint16_t off = 0; if (n >= 4) memcpy(&off, c + 2, 2); envoyerConfig(seq, off); break; }
    default: erreur(seq, E_TRAME);
  }
}

#if LUMIERE_BLE
// Les écritures BLE arrivent dans la tâche NimBLE : on les recopie et on les traite dans loop().
static uint8_t bleTrame[64]; static volatile size_t bleN = 0;

class CommandeCB : public NimBLECharacteristicCallbacks {
  void onWrite(NimBLECharacteristic *ch, NimBLEConnInfo &) override {
    std::string v = ch->getValue();
    if (bleN == 0 && v.size() <= sizeof(bleTrame)) { memcpy(bleTrame, v.data(), v.size()); bleN = v.size(); }
  }
};

static void demarrerBle() {
  NimBLEDevice::init("PhotoToCAD-Lumiere");
  NimBLEServer *srv = NimBLEDevice::createServer();
  NimBLEService *svc = srv->createService("7a3e1000-5c2b-4f0e-9a51-3d1c2b7e0a01");
  svc->createCharacteristic("7a3e1001-5c2b-4f0e-9a51-3d1c2b7e0a01", NIMBLE_PROPERTY::WRITE)->setCallbacks(new CommandeCB());
  chEtat = svc->createCharacteristic("7a3e1002-5c2b-4f0e-9a51-3d1c2b7e0a01", NIMBLE_PROPERTY::READ | NIMBLE_PROPERTY::NOTIFY);
  chConfig = svc->createCharacteristic("7a3e1003-5c2b-4f0e-9a51-3d1c2b7e0a01", NIMBLE_PROPERTY::READ);
  chConfig->setValue((const uint8_t *)CONFIG_JSON, sizeof(CONFIG_JSON) - 1);
  svc->start();
  NimBLEDevice::getAdvertising()->addServiceUUID(svc->getUUID());
  NimBLEDevice::getAdvertising()->start();
}
#endif

// ---------- boucle ----------
static uint8_t rx[320]; static size_t nrx = 0;

static void lireBus() {
  while (Serial1.available()) {
    uint8_t b = Serial1.read();
    if (b != 0) { if (nrx < sizeof(rx)) rx[nrx++] = b; continue; }
    uint8_t brut[320]; size_t n = cobsDecode(rx, nrx, brut); nrx = 0;
    if (n < 4) continue;
    uint16_t crc; memcpy(&crc, brut + n - 2, 2);
    if (crc16(brut, n - 2) != crc) continue;   // trame abîmée : ignorée, la base renverra
    traiter(brut, n - 2);
  }
}

static void surveiller() {
  static uint32_t tMesure = 0;
  if (millis() - tMesure > 500) {
    tMesure = millis();
    float u = analogReadMilliVolts(PIN_NTC) / 3300.0f;          // NTC côté masse
    float r = 10000.0f * u / max(1e-3f, 1.0f - u);
    temperatureC = 1.0f / (logf(r / 10000.0f) / 3950.0f + 1.0f / 298.15f) - 273.15f;
    bool chaud = temperatureC >= T_DERATE_C;
    if (chaud != bool(flags & F_THERMIQUE)) {
      flags = chaud ? (flags | F_THERMIQUE) : (flags & ~F_THERMIQUE);
      appliquer(consigne);
      envoyerEtat(seqScene);
    }
    if (temperatureC >= T_COUPURE_C && spotActif >= 0) { toutEteindre(); envoyerEtat(seqScene); }
  }
  bool allume = false;
  for (uint8_t i = 0; i < N_SOURCES; i++) allume |= niveau[i] > 0;
  if (allume && millis() - tDerniereCommande > dureeMaxMs) {
    toutEteindre(); flags |= F_CHIEN; envoyerEtat(seqScene);
  }
  // notification « stable » une fois le délai écoulé après un changement
  static uint32_t tNotifie = 0;
  if (tChangement != tNotifie && millis() - tChangement >= T_STABLE_MS) { tNotifie = tChangement; envoyerEtat(seqScene); }
  digitalWrite(PIN_LED_ETAT, allume);
}

void setup() {
  pinMode(PIN_LED_ETAT, OUTPUT);
  Serial1.begin(115200, SERIAL_8N1, PIN_BUS_RX, PIN_BUS_TX);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);
  Wire.beginTransmission(PCA9555_ADDR); Wire.write(0x06); Wire.write(0x00); Wire.write(0x00); Wire.endTransmission();
  pca9555Ecrire(0);
  ledcAttach(PIN_D1, PWM_FREQ, PWM_BITS);
  ledcAttach(PIN_D2, PWM_FREQ, PWM_BITS);
  ledcAttach(PIN_SPOT_LEVEL, PWM_FREQ, PWM_BITS);
  toutEteindre();
#if LUMIERE_BLE
  demarrerBle();
#endif
  annoncer();
}

void loop() {
  lireBus();
#if LUMIERE_BLE
  if (bleN) { traiter(bleTrame, bleN); bleN = 0; }
#endif
  surveiller();
  delay(1);
}
