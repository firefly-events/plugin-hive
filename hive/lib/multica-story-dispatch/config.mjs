import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';

// Multica connection settings, shared by cli.mjs (which needs them to call the
// API) and mcp-tools.mjs (which hides its tools until they are present).
// Env vars win over ~/.multica/config.json; the file is optional.
export async function loadConfig() {
  let fileConfig = {};
  try {
    const configPath = path.join(os.homedir(), '.multica', 'config.json');
    const raw = await fs.readFile(configPath, 'utf8');
    fileConfig = JSON.parse(raw);
  } catch {
    // config file is optional; env vars may supply everything
  }

  return {
    serverUrl:
      process.env.MULTICA_SERVER_URL ||
      fileConfig.server_url ||
      fileConfig.serverUrl ||
      fileConfig.url,
    token: process.env.MULTICA_TOKEN || fileConfig.token,
    workspaceId:
      process.env.MULTICA_WORKSPACE_ID ||
      fileConfig.workspace_id ||
      fileConfig.workspaceId,
  };
}

// True when every setting cli.mjs requires (see its MISSING_CONFIG checks) is set.
export function isConfigured(config) {
  return Boolean(config?.serverUrl && config?.token && config?.workspaceId);
}
