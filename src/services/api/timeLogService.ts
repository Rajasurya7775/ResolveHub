import { apiClient, buildApiUrl, getAuthHeaders } from './apiClient';

export interface TimeLogEntry {
  id: number;
  employee_id: string;
  employee_name: string;
  work_date: string | null;
  duration_minutes: number | null;
  work_description: string | null;
  logged_at: string | null;
}

export interface IssueTimeLogs {
  total_minutes: number;
  total_entries: number;
  your_minutes: number;
  entries: TimeLogEntry[];
}

// Matches TimeLogCreate in the backend OpenAPI contract.
export interface TimeLogCreate {
  work_date: string;
  hours: number;
  minutes: number;
  work_description: string;
}

function timeLogPath(issueId: string): string {
  return `/my-issues/${encodeURIComponent(issueId)}/time-logs`;
}

function errorMessage(message: string | undefined, fallback: string): string {
  if (!message) return fallback;
  try {
    const details: unknown = JSON.parse(message);
    if (Array.isArray(details)) {
      const errors = details.flatMap((detail) => typeof detail?.msg === 'string' ? [detail.msg] : []);
      if (errors.length) return errors.join(' ');
    }
  } catch {
    // Most API errors are already readable text.
  }
  return message;
}

export async function fetchIssueTimeLogs(issueId: string): Promise<IssueTimeLogs> {
  const response = await apiClient.get<IssueTimeLogs>(timeLogPath(issueId));
  if (!response.success) {
    throw new Error(errorMessage(response.message, 'Unable to load time logs.'));
  }
  const data = response.data;
  if (!data || !Array.isArray(data.entries) ||
    ![data.total_minutes, data.total_entries, data.your_minutes].every((value) => Number.isSafeInteger(value) && value >= 0)) {
    throw new Error('The time log response could not be read. Please try again.');
  }
  return data;
}

export async function createIssueTimeLog(issueId: string, payload: TimeLogCreate): Promise<void> {
  const response = await apiClient.post<TimeLogEntry>(timeLogPath(issueId), payload);
  if (!response.success) {
    throw new Error(errorMessage(response.message, 'Unable to save the time log. Please try again.'));
  }
}

export async function streamIssueTimeLogs(
  issueId: string,
  signal: AbortSignal,
  onCreated: () => void
): Promise<void> {
  const response = await fetch(buildApiUrl(`${timeLogPath(issueId)}/stream`), {
    headers: getAuthHeaders({ Accept: 'text/event-stream', 'Cache-Control': 'no-cache' }),
    credentials: 'include',
    signal
  });

  if (!response.ok || !response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new Error('Unable to connect to the time log stream.');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  let eventName = 'message';
  let dataLines: string[] = [];

  const dispatchEvent = () => {
    const name = eventName;
    const rawData = dataLines.join('\n');
    eventName = 'message';
    dataLines = [];
    if (name !== 'time_log_created' || !rawData) return;

    try {
      const payload: unknown = JSON.parse(rawData);
      if (
        payload && typeof payload === 'object' &&
        'event' in payload && payload.event === 'time_log_created' &&
        'issue_id' in payload && payload.issue_id === issueId &&
        'log_id' in payload && Number.isSafeInteger(payload.log_id)
      ) {
        onCreated();
      }
    } catch {
      // Ignore malformed events and keep the stream open.
    }
  };

  try {
    while (!signal.aborted) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split(/\r\n|\n|\r/);
      buffer = lines.pop() ?? '';

      for (const line of lines) {
        if (line === '') {
          dispatchEvent();
        } else if (!line.startsWith(':')) {
          const separator = line.indexOf(':');
          const field = separator < 0 ? line : line.slice(0, separator);
          const rawValue = separator < 0 ? '' : line.slice(separator + 1);
          const value = rawValue.startsWith(' ') ? rawValue.slice(1) : rawValue;
          if (field === 'event') eventName = value || 'message';
          if (field === 'data') dataLines.push(value);
        }
      }
    }
  } finally {
    reader.releaseLock();
  }
}
