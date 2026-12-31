import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { afterEach, test } from 'node:test';
import ts from 'typescript';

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

const client = await moduleUrl('../src/services/api/apiClient.ts');
const service = await moduleUrl('../src/services/api/issueService.ts', { './apiClient': client });
const { getIssueListDataSource } = await import(await moduleUrl(
  '../src/services/api/issueListDataSources.ts', { './issueService': service }
));
const originalFetch = globalThis.fetch;
const originalStorage = globalThis.localStorage;
afterEach(() => {
  globalThis.fetch = originalFetch;
  if (originalStorage === undefined) delete globalThis.localStorage;
  else globalThis.localStorage = originalStorage;
});

const issue = {
  issue_id: '004cfd00-a551-4284-a397-6c0d77dd2b25',
  issue_number: 'RES-1012',
  project: { project_name: 'ResolveHub' },
  issue_title: 'Unable to save',
  issue_type: 'BACKEND',
  issue_status: 'IN_PROGRESS',
  assigned_to: 42,
  assigned_to_name: 'Assignee',
  assigned_at: '2026-12-30T10:00:00Z',
  issue_created_at: '2026-12-29T09:00:00Z',
  issue_shift: 'A'
};

for (const [dashboard, endpoint] of [
  ['developer-my', '/api/v1/developer/my-issues'],
  ['support-assigned', '/api/v1/supporter/assigned-issues']
]) {
  test(`${dashboard} sends authenticated filters and normalizes server pagination`, async () => {
    globalThis.localStorage = { getItem: () => 'test-token' };
    let calls = 0;
    globalThis.fetch = async (url, options) => {
      calls++;
      const request = new URL(url);
      assert.equal(request.pathname, endpoint);
      assert.equal(options.method, 'GET');
      assert.equal(new Headers(options.headers).get('Authorization'), 'Bearer test-token');
      assert.deepEqual(Object.fromEntries(request.searchParams), {
        page: '2', page_size: '10', search: 'save', project_name: 'ResolveHub',
        issue_type: 'BACKEND', shift: 'A', issue_status: 'IN_PROGRESS',
        date_from: '2026-12-01', date_to: '2026-12-31'
      });
      return Response.json({ items: [issue], total: 31, page: 2, page_size: 10, total_pages: 4 });
    };
    const source = getIssueListDataSource('my-issues', dashboard);
    assert.ok(source);
    const response = await source.fetchIssues({
      page: 2, pageSize: 10, search: ' save ', projectName: 'ResolveHub',
      issueType: 'Backend', shift: 'Shift-A', status: 'In progress',
      dateFrom: '2026-12-01', dateTo: '2026-12-31'
    }, { id: 'current-user' });
    assert.equal(calls, 1);
    assert.equal(response.success, true);
    assert.equal(response.data.items[0].id, issue.issue_id);
    assert.equal(response.data.items[0].issueNumber, 'RES-1012');
    assert.equal(response.data.items[0].projectName, 'ResolveHub');
    assert.equal(response.data.items[0].title, 'Unable to save');
    assert.equal(response.data.items[0].status, 'In progress');
    assert.equal(response.data.items[0].assignedTo, 'Assignee');
    assert.equal(response.data.items[0].reportedDate, '2026-12-29');
    assert.deepEqual(response.data.pagination, {
      total_items: 31, total_pages: 4, current_page: 2,
      has_next: true, has_previous: true, page_size: 10
    });
  });

  test(`${dashboard} handles an empty result`, async () => {
    globalThis.fetch = async () => Response.json({ items: [], total: 0, page: 1, page_size: 10, total_pages: 0 });
    const response = await getIssueListDataSource('my-issues', dashboard).fetchIssues({}, {});
    assert.equal(response.success, true);
    assert.deepEqual(response.data.items, []);
    assert.equal(response.data.total, 0);
    assert.equal(response.data.hasNext, false);
    assert.equal(response.data.hasPrevious, false);
  });

  test(`${dashboard} surfaces authorization errors without falling back to other lists`, async () => {
    let calls = 0;
    globalThis.fetch = async (url) => {
      calls++;
      assert.equal(new URL(url).pathname, endpoint);
      return Response.json({ detail: 'Access denied' }, { status: 403 });
    };
    const response = await getIssueListDataSource('my-issues', dashboard).fetchIssues({}, {});
    assert.equal(response.success, false);
    assert.equal(response.status, 403);
    assert.equal(response.message, 'Access denied');
    assert.equal(response.data, undefined);
    assert.equal(calls, 1);
  });
}

test('rejects an invalid paginated response', async () => {
  globalThis.fetch = async () => Response.json([issue]);
  const response = await getIssueListDataSource('my-issues', 'developer-my').fetchIssues({}, {});
  assert.equal(response.success, false);
  assert.match(response.message, /invalid paginated issue list/);
});

test('reports network failure', async () => {
  globalThis.fetch = async () => { throw new Error('Backend unavailable'); };
  const response = await getIssueListDataSource('my-issues', 'support-assigned').fetchIssues({}, {});
  assert.equal(response.success, false);
  assert.equal(response.message, 'Backend unavailable');
});
