import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { afterEach, test } from 'node:test';
import ts from 'typescript';

// Load the actual TypeScript modules without a separate test framework or emitted files.
async function moduleUrl(path, dependencies = {}) {
  const source = await readFile(new URL(path, import.meta.url), 'utf8');
  let { outputText } = ts.transpileModule(source, {
    compilerOptions: { target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext }
  });
  for (const [specifier, url] of Object.entries(dependencies)) {
    outputText = outputText.replace(`from '${specifier}'`, `from '${url}'`);
  }
  return `data:text/javascript;base64,${Buffer.from(outputText).toString('base64')}`;
}

const apiClient = await moduleUrl('../src/services/api/apiClient.ts');
const { apiSendMessage, apiDownloadMessageAttachment, normalizeDiscussionMessage } = await import(
  await moduleUrl('../src/services/api/issueService.ts', { './apiClient': apiClient })
);

const originalFetch = globalThis.fetch;
const originalStorage = globalThis.localStorage;
afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalStorage === undefined) delete globalThis.localStorage;
  else globalThis.localStorage = originalStorage;
});

const rawMessage = {
  id: 'message-1',
  issue_id: 'issue-1',
  markdown: '',
  attachments: [{ attachment_id: 42, file_name: 'evidence.txt', file_size: 0 }]
};

test('normalizes backend attachments and preserves them through WebSocket echo normalization', () => {
  const message = normalizeDiscussionMessage(rawMessage, 'issue-1');
  assert.deepEqual(message.attachments, [{ id: '42', name: 'evidence.txt', size: 0 }]);
  assert.deepEqual(normalizeDiscussionMessage(message, 'issue-1').attachments, message.attachments);
});

test('supports older single attachment messages and omitted attachment fields', () => {
  const legacy = normalizeDiscussionMessage({ id: 'old', attachment: { name: 'old.pdf', size: '2 KB' } }, 'issue-1');
  assert.deepEqual(legacy.attachments, [{ id: undefined, name: 'old.pdf', size: '2 KB' }]);
  assert.equal(normalizeDiscussionMessage({ id: 'text', markdown: 'hello' }, 'issue-1').attachments, undefined);
  assert.deepEqual(normalizeDiscussionMessage({ id: 'empty', attachments: [] }, 'issue-1').attachments, []);
});

test('uploads multiple files and caption as authenticated multipart data', async () => {
  globalThis.localStorage = { getItem: (key) => key === 'resolvehub_auth_token' ? 'test-token' : null };
  const files = [new File(['first'], 'first.txt'), new File(['second'], 'second.txt')];
  let calls = 0;
  globalThis.fetch = async (url, options) => {
    calls++;
    assert.ok(url.endsWith('/my-issues/issue%2F1/messages/attachments'));
    assert.equal(options.method, 'POST');
    assert.equal(options.headers.get('Authorization'), 'Bearer test-token');
    assert.equal(options.headers.has('Content-Type'), false);
    assert.ok(options.body instanceof FormData);
    assert.deepEqual(options.body.getAll('files').map((file) => file.name), ['first.txt', 'second.txt']);
    assert.equal(options.body.get('markdown'), 'Evidence');
    return Response.json({ ...rawMessage, markdown: 'Evidence' });
  };
  const result = await apiSendMessage('issue/1', 'Evidence', undefined, undefined, files);
  assert.equal(result.success, true);
  assert.equal(result.message.attachments[0].id, '42');
  assert.equal(calls, 1);
});

test('sends file-only messages without requiring a caption', async () => {
  globalThis.fetch = async (_url, options) => {
    assert.equal(options.body.has('markdown'), false);
    assert.equal(options.body.getAll('files').length, 1);
    return Response.json({ data: rawMessage });
  };
  const result = await apiSendMessage('issue-1', '', undefined, undefined, [new File(['data'], 'evidence.txt')]);
  assert.equal(result.success, true);
  assert.equal(result.message.message, '');
});

test('keeps text-only messages on the existing JSON endpoint', async () => {
  globalThis.fetch = async (url, options) => {
    assert.ok(url.endsWith('/my-issues/issue-1/messages'));
    assert.equal(new Headers(options.headers).get('Content-Type'), 'application/json');
    assert.equal(JSON.parse(options.body).markdown, 'Hello');
    return Response.json({ ...rawMessage, markdown: 'Hello', attachments: [] });
  };
  assert.equal((await apiSendMessage('issue-1', 'Hello', '1', 'Sender')).success, true);
});

test('returns validation errors without retrying attachment POSTs', async () => {
  let calls = 0;
  globalThis.fetch = async () => {
    calls++;
    return Response.json({ detail: 'Too many files' }, { status: 422 });
  };
  const result = await apiSendMessage('issue-1', '', undefined, undefined, [new File(['data'], 'evidence.txt')]);
  assert.equal(result.success, false);
  assert.equal(result.error, 'Too many files');
  assert.equal(calls, 1);
});

test('reports network errors and malformed upload responses', async () => {
  const file = new File(['data'], 'evidence.txt');
  globalThis.fetch = async () => { throw new Error('Connection lost'); };
  assert.equal((await apiSendMessage('issue-1', '', undefined, undefined, [file])).error, 'Connection lost');
  globalThis.fetch = async () => Response.json({ success: true });
  assert.equal((await apiSendMessage('issue-1', '', undefined, undefined, [file])).success, false);
});

test('downloads attachment bytes with authentication and encoded identifiers', async () => {
  globalThis.localStorage = { getItem: () => 'test-token' };
  globalThis.fetch = async (url, options) => {
    assert.ok(url.endsWith('/my-issues/issue%2F1/messages/attachments/file%2F1?download=true'));
    assert.equal(new Headers(options.headers).get('Authorization'), 'Bearer test-token');
    return new Response('file contents');
  };
  assert.equal(await (await apiDownloadMessageAttachment('issue/1', 'file/1')).text(), 'file contents');
});

test('rejects failed downloads instead of saving an error response', async () => {
  globalThis.fetch = async () => new Response('Forbidden', { status: 403 });
  await assert.rejects(apiDownloadMessageAttachment('issue-1', '42'), /Could not download attachment \(403\)/);
});
