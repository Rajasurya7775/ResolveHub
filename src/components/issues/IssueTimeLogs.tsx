import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { createIssueTimeLog, fetchIssueTimeLogs, IssueTimeLogs as TimeLogs, streamIssueTimeLogs, TimeLogCreate } from '../../services/api/timeLogService';
import { formatDate, formatDateTime, formatDurationMinutes } from '../../utils/dateUtils';

interface TimeLogForm {
  workDate: string;
  hours: string;
  minutes: string;
  description: string;
}

type FormErrors = Partial<Record<keyof TimeLogForm | 'duration', string>>;

// The hours and minutes limits match the backend's TimeLogCreate schema.
const MAX_HOURS = 35791394;

function emptyForm(): TimeLogForm {
  const today = new Date();
  const workDate = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, '0')}-${String(today.getDate()).padStart(2, '0')}`;
  return { workDate, hours: '0', minutes: '0', description: '' };
}

export function validateTimeLogForm(form: TimeLogForm): FormErrors {
  const errors: FormErrors = {};
  const parsedDate = new Date(`${form.workDate}T00:00:00Z`);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(form.workDate) || Number.isNaN(parsedDate.getTime()) ||
    parsedDate.toISOString().slice(0, 10) !== form.workDate || form.workDate.startsWith('0000')) {
    errors.workDate = 'Select a valid work date.';
  }
  const hours = Number(form.hours);
  const minutes = Number(form.minutes);
  if (!form.hours.trim() || !Number.isInteger(hours) || hours < 0 || hours > MAX_HOURS) {
    errors.hours = `Enter whole hours between 0 and ${MAX_HOURS.toLocaleString()}.`;
  }
  if (!form.minutes.trim() || !Number.isInteger(minutes) || minutes < 0 || minutes > 59) {
    errors.minutes = 'Enter whole minutes between 0 and 59.';
  }
  if (!errors.hours && !errors.minutes && hours * 60 + minutes <= 0) {
    errors.duration = 'Duration must be greater than zero.';
  }
  if (!form.description.trim()) errors.description = 'Enter a work description.';
  return errors;
}

export function IssueTimeLogs({ issueId, active }: { issueId: string; active: boolean }) {
  const [data, setData] = useState<TimeLogs | null>(null);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState<TimeLogForm>(emptyForm);
  const [errors, setErrors] = useState<FormErrors>({});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [success, setSuccess] = useState('');
  const mounted = useRef(false);
  const requestId = useRef(0);
  const submitting = useRef(false);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      requestId.current++;
    };
  }, []);

  const refresh = useCallback(async () => {
    const request = ++requestId.current;
    setLoading(true);
    setFetchError('');
    try {
      const result = await fetchIssueTimeLogs(issueId);
      if (mounted.current && request === requestId.current) setData(result);
    } catch (error) {
      if (mounted.current && request === requestId.current) {
        setFetchError(error instanceof Error ? error.message : 'Unable to load time logs.');
      }
    } finally {
      if (mounted.current && request === requestId.current) setLoading(false);
    }
  }, [issueId]);

  useEffect(() => {
    if (active) void refresh();
  }, [active, refresh]);

  useEffect(() => {
    if (!active) return;

    let stopped = false;
    let controller: AbortController | null = null;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
    let reconnectDelay = 1000;

    const connect = async () => {
      while (!stopped) {
        controller = new AbortController();
        try {
          await streamIssueTimeLogs(issueId, controller.signal, () => {
            if (!stopped) void refresh();
          });
          if (!stopped && !controller.signal.aborted) {
            throw new Error('Time log stream closed.');
          }
        } catch {
          if (stopped || controller.signal.aborted) return;
        }

        if (stopped) return;
        await new Promise<void>((resolve) => {
          reconnectTimer = setTimeout(() => {
            reconnectTimer = null;
            resolve();
          }, reconnectDelay);
        });
        reconnectDelay = Math.min(Math.round(reconnectDelay * 1.5), 30000);
      }
    };

    void connect();
    return () => {
      stopped = true;
      controller?.abort();
      if (reconnectTimer !== null) clearTimeout(reconnectTimer);
    };
  }, [active, issueId, refresh]);

  const changeField = (field: keyof TimeLogForm, value: string) => {
    setForm((previous) => ({ ...previous, [field]: value }));
    setErrors((previous) => ({ ...previous, [field]: undefined, duration: undefined }));
    setSaveError('');
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting.current) return;
    const validation = validateTimeLogForm(form);
    setErrors(validation);
    if (Object.keys(validation).length) return;

    const payload: TimeLogCreate = {
      work_date: form.workDate,
      hours: Number(form.hours),
      minutes: Number(form.minutes),
      work_description: form.description.trim()
    };
    submitting.current = true;
    setSaving(true);
    setSaveError('');
    setSuccess('');
    try {
      await createIssueTimeLog(issueId, payload);
      if (!mounted.current) return;
      setSuccess('Time log saved successfully.');
      setShowForm(false);
      setForm(emptyForm());
      setErrors({});
      await refresh();
    } catch (error) {
      if (mounted.current) {
        setSaveError(error instanceof Error ? error.message : 'Unable to save the time log. Please try again.');
      }
    } finally {
      submitting.current = false;
      if (mounted.current) setSaving(false);
    }
  };

  return (
    <div className="flex-grow-1 min-h-0 overflow-y-auto p-3 bg-white small" aria-busy={loading}>
      <h6 className="fw-bold text-navy mb-3">Time Logs</h6>
      <div className="row g-2 mb-3" aria-label="Time log summary">
        {[
          { label: 'Total Time', value: data ? formatDurationMinutes(data.total_minutes) : '—' },
          { label: 'Entries', value: data ? data.total_entries.toLocaleString() : '—' },
          { label: 'Your Time', value: data ? formatDurationMinutes(data.your_minutes) : '—' }
        ].map(({ label, value }) => (
          <div className="col-4" key={label}>
            <div className="border rounded-3 bg-light p-2 h-100">
              <div className="text-secondary small mb-1">{label}</div>
              <div className="fw-bold text-navy text-break">{value}</div>
            </div>
          </div>
        ))}
      </div>

      {success && (
        <div className="alert alert-success py-2 d-flex align-items-center justify-content-between gap-2" role="status">
          <span>{success}</span>
          <button type="button" className="btn-close" aria-label="Dismiss success notification" onClick={() => setSuccess('')} />
        </div>
      )}
      {fetchError && (
        <div className="alert alert-danger py-2" role="alert">
          <div className="text-break mb-2">{fetchError}</div>
          <button type="button" className="btn btn-sm btn-outline-danger" disabled={loading || saving} onClick={() => void refresh()}>Retry</button>
        </div>
      )}

      {!showForm ? (
        <button type="button" className="btn btn-primary btn-sm mb-3" disabled={saving} onClick={() => {
          setSuccess('');
          setShowForm(true);
        }}>
          <i className="bi bi-plus-lg me-1" aria-hidden="true" />Add Time Log
        </button>
      ) : (
        <form className="border rounded-3 bg-light p-3 mb-3" onSubmit={save} noValidate aria-label="Add time log">
          <h6 className="fw-semibold text-navy mb-3">Add Time Log</h6>
          {saveError && <div className="alert alert-danger py-2 text-break" role="alert">{saveError}</div>}
          <fieldset disabled={saving}>
            <div className="row g-3">
              <div className="col-12">
                <label htmlFor="time-log-date" className="form-label fw-medium">Work Date <span className="text-danger">*</span></label>
                <input id="time-log-date" type="date" required className={`form-control form-control-sm ${errors.workDate ? 'is-invalid' : ''}`}
                  value={form.workDate} onChange={(event) => changeField('workDate', event.target.value)}
                  aria-invalid={Boolean(errors.workDate)} aria-describedby={errors.workDate ? 'time-log-date-error' : undefined} />
                {errors.workDate && <div id="time-log-date-error" className="invalid-feedback">{errors.workDate}</div>}
              </div>
              <div className="col-6">
                <label htmlFor="time-log-hours" className="form-label fw-medium">Hours <span className="text-danger">*</span></label>
                <input id="time-log-hours" type="number" min="0" max={MAX_HOURS} step="1" required
                  className={`form-control form-control-sm ${errors.hours ? 'is-invalid' : ''}`} value={form.hours}
                  onChange={(event) => changeField('hours', event.target.value)} aria-invalid={Boolean(errors.hours)}
                  aria-describedby={errors.hours ? 'time-log-hours-error' : undefined} />
                {errors.hours && <div id="time-log-hours-error" className="invalid-feedback">{errors.hours}</div>}
              </div>
              <div className="col-6">
                <label htmlFor="time-log-minutes" className="form-label fw-medium">Minutes <span className="text-danger">*</span></label>
                <input id="time-log-minutes" type="number" min="0" max="59" step="1" required
                  className={`form-control form-control-sm ${errors.minutes ? 'is-invalid' : ''}`} value={form.minutes}
                  onChange={(event) => changeField('minutes', event.target.value)} aria-invalid={Boolean(errors.minutes)}
                  aria-describedby={errors.minutes ? 'time-log-minutes-error' : undefined} />
                {errors.minutes && <div id="time-log-minutes-error" className="invalid-feedback">{errors.minutes}</div>}
              </div>
              {errors.duration && <div className="col-12 text-danger mt-2" role="alert">{errors.duration}</div>}
              <div className="col-12">
                <label htmlFor="time-log-description" className="form-label fw-medium">Work Description <span className="text-danger">*</span></label>
                <textarea id="time-log-description" rows={3} required
                  className={`form-control form-control-sm ${errors.description ? 'is-invalid' : ''}`} value={form.description}
                  placeholder="Describe the work completed..." onChange={(event) => changeField('description', event.target.value)}
                  aria-invalid={Boolean(errors.description)} aria-describedby={errors.description ? 'time-log-description-error' : undefined} />
                {errors.description && <div id="time-log-description-error" className="invalid-feedback">{errors.description}</div>}
              </div>
              <div className="col-12 d-flex flex-wrap gap-2">
                <button type="submit" className="btn btn-primary btn-sm">
                  {saving && <span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />}
                  {saving ? 'Saving...' : 'Save Time Log'}
                </button>
                <button type="button" className="btn btn-outline-secondary btn-sm" onClick={() => {
                  setShowForm(false);
                  setForm(emptyForm());
                  setErrors({});
                  setSaveError('');
                }}>Cancel</button>
              </div>
            </div>
          </fieldset>
        </form>
      )}

      {loading && <p className="text-secondary py-3 text-center" role="status"><span className="spinner-border spinner-border-sm me-2" aria-hidden="true" />Loading time logs...</p>}
      {data && data.entries.length === 0 ? (
        <div className="text-center text-secondary py-4 border rounded-3 bg-light">
          <i className="bi bi-clock d-block fs-3 mb-2" aria-hidden="true" />
          <p className="fw-medium mb-1">No time logs yet.</p>
          <p className="mb-0">Add a time log to record work on this issue.</p>
        </div>
      ) : data && (
        <div className="table-responsive border rounded-3">
          <table className="table table-hover table-sm align-middle mb-0" style={{ minWidth: 580 }}>
            <caption className="visually-hidden">Time logs for this issue</caption>
            <thead className="table-light">
              <tr>{['Date', 'Employee', 'Duration', 'Work Description', 'Logged At'].map((label) => <th scope="col" key={label} className="px-2 py-2 text-secondary fw-semibold text-nowrap">{label}</th>)}</tr>
            </thead>
            <tbody>
              {data.entries.map((entry) => (
                <tr key={entry.id}>
                  <td className="px-2 py-2 text-nowrap">{entry.work_date ? formatDate(`${entry.work_date}T00:00:00`) : '—'}</td>
                  <td className="px-2 py-2 text-break">
                    <div className="fw-medium text-navy">{entry.employee_name}</div>
                    <div className="small text-secondary">{entry.employee_id}</div>
                  </td>
                  <td className="px-2 py-2 text-nowrap fw-medium">{entry.duration_minutes == null ? '—' : formatDurationMinutes(entry.duration_minutes)}</td>
                  <td className="px-2 py-2 text-break" style={{ minWidth: 150, maxWidth: 280, whiteSpace: 'pre-wrap' }}>{entry.work_description || '—'}</td>
                  <td className="px-2 py-2 text-nowrap text-secondary">{entry.logged_at ? formatDateTime(entry.logged_at) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
