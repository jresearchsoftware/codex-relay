import { loadConsumer, selectRepositoryConsumer } from './consumer-config.mjs';

// Explicit protected configuration only; no checkout search or Task state.
export const INSTALLATION_CONSUMER = loadConsumer(process.env.RELAY_CONSUMER_CONFIG);
export const CONSUMER = selectRepositoryConsumer(INSTALLATION_CONSUMER,
  process.env.RELAY_REPOSITORY ?? (INSTALLATION_CONSUMER.repositories ? process.env.GITHUB_REPOSITORY : undefined));
