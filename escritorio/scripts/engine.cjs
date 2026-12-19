const { spawn } = require('node:child_process');
const { existsSync } = require('node:fs');
const { join } = require('node:path');

const ACTIONS = new Set(['workspace', 'project', 'read', 'save', 'create_project', 'create_node', 'create_character', 'character_appearances', 'history', 'chat', 'review_status', 'review', 'review_overview', 'settings', 'doctor', 'export', 'factory_status', 'factory_propose', 'factory_approve_task', 'factory_reject_task', 'factory_run', 'factory_preview', 'factory_accept', 'factory_decline', 'factory_audit']);

function validateRequest(request) {
  if (!request || typeof request !== 'object' || Array.isArray(request) || !ACTIONS.has(request.action)) {
    throw new Error('Operación de escritorio no permitida');
  }
  const input = JSON.stringify(request);
  if (Buffer.byteLength(input) > 2_000_000) throw new Error('Petición demasiado grande');
  return input;
}

function engineCommand({ packaged, resources, sourceRoot, python }) {
  if (packaged) {
    return { executable: join(resources, 'engine', `morgenstern-engine${process.platform === 'win32' ? '.exe' : ''}`), args: [] };
  }
  const venv = join(sourceRoot, process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python');
  return { executable: python || (existsSync(venv) ? venv : process.platform === 'win32' ? 'python' : 'python3'), args: ['-m', 'herramientas.desktop.bridge'] };
}

function requestEngine(request, { command, cwd, env = process.env, timeoutMs = 180_000 }) {
  const input = validateRequest(request);
  return new Promise((resolve, reject) => {
    const child = spawn(command.executable, command.args, {
      cwd, env: { ...env, PYTHONIOENCODING: 'utf-8' }, windowsHide: true, shell: false,
    });
    let output = '';
    let error = '';
    let settled = false;
    const finish = (failure, result) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      if (failure) reject(failure); else resolve(result);
    };
    const timer = setTimeout(() => {
      child.kill(); finish(new Error('El motor superó el tiempo de espera. Los cambios guardados permanecen en disco.'));
    }, timeoutMs);
    child.stdout.setEncoding('utf8');
    child.stderr.setEncoding('utf8');
    child.stdout.on('data', chunk => {
      output += chunk;
      if (Buffer.byteLength(output) > 8_000_000) { child.kill(); finish(new Error('La respuesta del motor es demasiado grande.')); }
    });
    child.stderr.on('data', chunk => { error = (error + chunk).slice(-8000); });
    child.on('error', cause => finish(new Error(`No se pudo iniciar el motor: ${cause.message}`)));
    child.stdin.on('error', cause => finish(new Error(`No se pudo enviar la petición: ${cause.message}`)));
    child.on('close', code => {
      if (code !== 0) { finish(new Error(`El motor terminó con código ${code}: ${error || 'sin diagnóstico'}`)); return; }
      try {
        const response = JSON.parse(output);
        if (typeof response.ok !== 'boolean') throw new Error('Contrato JSON inválido');
        finish(null, response);
      } catch (cause) { finish(new Error(`Respuesta del motor inválida: ${cause.message}`)); }
    });
    child.stdin.end(input);
  });
}
module.exports = { engineCommand, requestEngine, validateRequest };
