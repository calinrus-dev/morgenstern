const { test } = require('node:test');
const assert = require('node:assert/strict');
const { requestEngine, validateRequest, engineCommand } = require('./engine.cjs');

const options = script => ({ command: { executable: process.execPath, args: ['-e', script] }, cwd: process.cwd() });
test('El puente rechaza operaciones arbitrarias y peticiones excesivas', () => {
  assert.throws(() => validateRequest({ action: 'exec', command: 'rm' }));
  assert.throws(() => validateRequest({ action: 'chat', message: 'é'.repeat(1_000_001) }));
  assert.throws(() => validateRequest([]));
});
test('El protocolo conserva UTF-8 y entrega errores del motor', async () => {
  const result = await requestEngine({ action: 'workspace' }, options("process.stdin.resume();process.stdin.on('end',()=>process.stdout.write(JSON.stringify({ok:true,data:'Última luz ✦'})))"));
  assert.equal(result.data, 'Última luz ✦');
  const failure = await requestEngine({ action: 'workspace' }, options("process.stdout.write(JSON.stringify({ok:false,error:'Documento cambió'}))"));
  assert.equal(failure.ok, false);
});
test('El puente falla ante respuestas corruptas, crashes y tiempos agotados', async () => {
  await assert.rejects(requestEngine({ action: 'workspace' }, options("process.stdout.write('INVALIDO')")), /inválida/);
  await assert.rejects(requestEngine({ action: 'workspace' }, options("process.stderr.write('crash');process.exit(2)")), /código 2/);
  await assert.rejects(requestEngine({ action: 'workspace' }, { ...options('setTimeout(()=>{},10000)'), timeoutMs: 50 }), /tiempo de espera/);
});
test('La distribución utiliza un motor incluido y no depende de Python del sistema', () => {
  const command = engineCommand({ packaged: true, resources: '/app/resources', sourceRoot: '/source', python: '/outside/python' });
  assert.match(command.executable, /resources[\\/]engine[\\/]morgenstern-engine/);
  assert.deepEqual(command.args, []);
});
