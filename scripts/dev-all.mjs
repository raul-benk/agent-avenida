import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const rootDir = path.resolve(__dirname, "..");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");
const backendEnvPath = path.join(backendDir, ".env");

let composeProcess = null;
let frontendProcess = null;
let shuttingDown = false;

function log(message) {
  process.stdout.write(`${message}\n`);
}

function fail(message) {
  process.stderr.write(`${message}\n`);
  process.exit(1);
}

function prefixStream(stream, prefix) {
  let buffer = "";

  stream.on("data", (chunk) => {
    buffer += chunk.toString();

    while (buffer.includes("\n")) {
      const newlineIndex = buffer.indexOf("\n");
      const line = buffer.slice(0, newlineIndex);
      buffer = buffer.slice(newlineIndex + 1);
      process.stdout.write(`${prefix} ${line}\n`);
    }
  });

  stream.on("end", () => {
    if (buffer.length > 0) {
      process.stdout.write(`${prefix} ${buffer}\n`);
      buffer = "";
    }
  });
}

function spawnLogged(command, args, cwd, prefix) {
  const child = spawn(command, args, {
    cwd,
    env: process.env,
    stdio: ["inherit", "pipe", "pipe"],
  });

  prefixStream(child.stdout, prefix);
  prefixStream(child.stderr, prefix);

  return child;
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function runOnce(command, args, cwd) {
  return new Promise((resolve) => {
    const child = spawn(command, args, {
      cwd,
      env: process.env,
      stdio: ["ignore", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";

    child.stdout.on("data", (chunk) => {
      stdout += chunk.toString();
    });

    child.stderr.on("data", (chunk) => {
      stderr += chunk.toString();
    });

    child.on("close", (code) => {
      resolve({
        code,
        stdout: stdout.trim(),
        stderr: stderr.trim(),
      });
    });
  });
}

async function waitForMigration(maxAttempts = 60) {
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    if (composeProcess?.exitCode !== null) {
      fail("`docker compose up --build` encerrou antes das migrations concluirem.");
    }

    const result = await runOnce(
      "docker",
      ["compose", "exec", "-T", "api", "alembic", "upgrade", "head"],
      backendDir,
    );

    if (result.code === 0) {
      log("\n[migrations] alembic upgrade head aplicado com sucesso.");
      return;
    }

    log(`[migrations] aguardando API/container subir (${attempt}/${maxAttempts})...`);
    await sleep(2000);
  }

  fail("Nao foi possivel aplicar `alembic upgrade head` no tempo esperado.");
}

async function main() {
  if (!fs.existsSync(backendEnvPath)) {
    fail(`Arquivo ausente: ${backendEnvPath}\nCrie o .env do backend antes de rodar \`npm run dev:all\`.`);
  }

  log("Iniciando backend, banco, migrations e frontend...");

  composeProcess = spawnLogged(
    "docker",
    ["compose", "up", "--build"],
    backendDir,
    "[backend]",
  );

  composeProcess.on("close", (code) => {
    if (!shuttingDown && code !== 0) {
      fail(`\`docker compose up --build\` encerrou com codigo ${code}.`);
    }
  });

  await waitForMigration();

  frontendProcess = spawnLogged("npm", ["run", "dev"], frontendDir, "[frontend]");

  frontendProcess.on("close", (code) => {
    if (!shuttingDown && code !== 0) {
      fail(`\`npm run dev\` do frontend encerrou com codigo ${code}.`);
    }
  });

  log("");
  log("Ambiente iniciado.");
  log("Frontend: http://localhost:8080");
  log("Backend: http://localhost:3232");
  log("Health: http://localhost:3232/health");
  log("");
  log("Use Ctrl+C neste terminal para encerrar tudo.");
}

function shutdown(signal) {
  if (shuttingDown) {
    return;
  }

  shuttingDown = true;
  log(`\nEncerrando ambiente (${signal})...`);

  if (frontendProcess && frontendProcess.exitCode === null) {
    frontendProcess.kill("SIGINT");
  }

  if (composeProcess && composeProcess.exitCode === null) {
    composeProcess.kill("SIGINT");
  }

  setTimeout(() => process.exit(0), 500);
}

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));

main().catch((error) => {
  fail(error instanceof Error ? error.message : String(error));
});
