import { apiClient } from './apiClient';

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
