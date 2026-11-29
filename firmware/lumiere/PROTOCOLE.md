# Protocole du module lumière

Même charge utile sur deux transports. L'appli parle toujours en BLE à la base (ESP32-S3), qui relaie vers le module lumière sur le bus d'accessoires. Avec le kit Starter sans base, l'appli parle directement en BLE à la carte lumière (ESP32-C3).

| Transport | Encadrement |
| --- | --- |
| Bus d'accessoires (port 2 de la base, 4 contacts V+ / masse / TX / RX) | 115 200 bauds 8N1. Trame = COBS(charge + CRC-16/CCITT-FALSE petit-boutiste) suivie de `0x00`. Trame à CRC faux ignorée. |
| BLE | Service `7a3e1000-5c2b-4f0e-9a51-3d1c2b7e0a01`. Commande `…1001` (écriture), État `…1002` (lecture + notification), Config `…1003` (lecture longue). MTU négocié ≥ 64 octets. |

Implémentation de référence et tests : [`protocole/lumiere_proto.py`](protocole/lumiere_proto.py). Le firmware [`lumiere/lumiere.ino`](lumiere/lumiere.ino) reprend le même CRC et le même COBS (vérifié octet par octet sur PC).

## Index des sources (taille M)

| Index | Id | Type | Courant max |
| --- | --- | --- | --- |
| 0 | D1 | diffus, corniche arrière | 250 mA (ruban 12 V) |
| 1 | D2 | diffus, corniche de côté | 180 mA (ruban 12 V) |
| 2 | D3 | diffus d'appoint sur le bras (option, câblé sur la carte du bras) | 150 mA |
| 3 à 5 | B1, B2, B3 | spots hauts, corniche arrière | 700 mA |
| 6, 7 | C1, C2 | spots hauts, corniche de côté | 700 mA |
| 8 | M1 | spot haut, mât avant droit | 700 mA |
| 9 à 11 | R1, R2, R3 | spots rasants, palets des coins | 700 mA |
| 12 | R4 | spot rasant, bas du mât | 700 mA |

Positions, axes et calibration : `lumiere.json` du projet (voir le README du module), dont la version nominale est `hardware/lumiere/sources/sources_M.json`.

## Trames

Entiers petit-boutistes. Chaque trame commence par `type` (u8) et `seq` (u8, choisi par l'émetteur de la commande et renvoyé dans la réponse).

| Type | Sens | Corps | Rôle |
| --- | --- | --- | --- |
| `0x01` ANNONCE | module → base | module u8 (`0x02` = lumière), version 3 × u8, puissance crête u16 (0,1 W), nb sources u8 | Envoyée au branchement et au démarrage. 12,0 W pour le module piloté. |
| `0x10` GET_CONFIG | → module | offset u16 | Demande un bloc de la configuration JSON. |
| `0x90` CONFIG | module → | offset u16, total u16, données (≤ 200 octets) | Configuration JSON par blocs. |
| `0x11` SET_SCENE | → module | durée max u8 (s, 0 = 120 s), n u8, n × (index u8, niveau u16 0-1000) | Scène complète et atomique : les sources absentes sont éteintes. Au plus un spot allumé. |
| `0x12` OFF | → module | rien | Tout éteindre. |
| `0x13` GET_ETAT | → module | rien | Demande l'état. |
| `0x93` ETAT | module → | drapeaux u8, t_ms u32, température i16 (0,1 °C), n u8, n × (index u8, niveau u16, courant_mA u16) | Envoyé tout de suite après SET_SCENE (non stable), puis une 2e fois quand l'éclairage est stable (20 ms). |
| `0x9F` ERREUR | module → | code u8 | 1 trame invalide, 2 source inconnue ou déportée, 3 plus d'un spot, 4 niveau hors plage, 5 coupure thermique. |

Drapeaux de l'état : bit 0 stable, bit 1 limitation thermique (spots à 50 %), bit 2 extinction par le chien de garde, bit 3 source en défaut, bit 4 verrou laser (V2).

## Séquence de prise de vue

L'appli pilote chaque photo pas à pas. C'est plus lent qu'une séquence pré-chargée (environ 60 ms de plus par photo), mais chaque photo porte l'état réellement appliqué.

1. `SET_SCENE(seq = n, …)`.
2. Attendre une trame `ETAT` avec `seq = n` et le bit stable. Délai maximal : 500 ms, sinon recommencer une fois puis signaler.
3. Déclencher la photo avec exposition, ISO, balance des blancs et mise au point verrouillées.
4. Écrire dans `poses.jsonl` le champ `eclairage` à partir de cette trame `ETAT` (niveaux appliqués, courant, température, drapeaux), pas à partir de la commande.

Pour une vue en stéréo photométrique : une photo « noir » (OFF), puis une photo par spot retenu, puis une photo diffuse. Les spots dont le faisceau contient la caméra pour l'élévation du bras courante sont écartés (tableau dans le README du module).

## Sécurité

- Chien de garde : sans commande pendant la durée max de la scène, tout s'éteint (bit 2).
- Température de la carte au-dessus de 60 °C : spots limités à 50 % (bit 1). Au-dessus de 70 °C : spots coupés, erreur 5.
- Changement de spot : le driver commun est mis à zéro, l'aiguillage change, puis le courant remonte. Pas de pointe de courant dans la LED.
- V2 lumière structurée laser : une caractéristique séparée, un verrou matériel (contact de capot) et une durée d'émission bornée par le firmware. Voir le README.
