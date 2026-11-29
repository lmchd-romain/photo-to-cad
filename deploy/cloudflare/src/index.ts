// Worker frontal : transmet toutes les requêtes au conteneur photo-to-cad.
// Une seule instance nommée suffit au démarrage ; passer à getRandom() quand la charge le demandera
// (le serveur est sans état : tout est dans R2).
import { Container, getContainer } from "@cloudflare/containers";

interface Env {
  P2C: DurableObjectNamespace<P2CServer>;
  P2C_BASE_URL: string;
  P2C_S3_BUCKET: string;
  P2C_S3_ENDPOINT: string;
  P2C_TRIAL_DAYS: string;
  P2C_RETENTION_DAYS_TRIAL: string;
  P2C_RETENTION_DAYS_PRO: string;
  AWS_ACCESS_KEY_ID: string;
  AWS_SECRET_ACCESS_KEY: string;
}

export class P2CServer extends Container<Env> {
  defaultPort = 8080;
  sleepAfter = "10m";
  constructor(ctx: DurableObjectState, env: Env) {
    super(ctx, env);
    this.envVars = {
      P2C_BASE_URL: env.P2C_BASE_URL,
      P2C_S3_BUCKET: env.P2C_S3_BUCKET,
      P2C_S3_ENDPOINT: env.P2C_S3_ENDPOINT,
      P2C_TRIAL_DAYS: env.P2C_TRIAL_DAYS,
      P2C_RETENTION_DAYS_TRIAL: env.P2C_RETENTION_DAYS_TRIAL,
      P2C_RETENTION_DAYS_PRO: env.P2C_RETENTION_DAYS_PRO,
      AWS_ACCESS_KEY_ID: env.AWS_ACCESS_KEY_ID,
      AWS_SECRET_ACCESS_KEY: env.AWS_SECRET_ACCESS_KEY,
    };
  }
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    return getContainer(env.P2C, "main").fetch(request);
  },
};
