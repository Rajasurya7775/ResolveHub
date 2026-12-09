import React from 'react';
import { Issue } from '../../types/issue';
import { StatusBadge } from '../common/StatusBadge';

export interface IssueTableProps {
  issues: Issue[];
  isLoading: boolean;
  onRowClick: (issue: Issue) => void;
  emptyMessage?: string;
  scrollContainerRef?: React.RefObject<HTMLDivElement>;
}

export const IssueTable: React.FC<IssueTableProps> = ({
  issues,
  isLoading,
  onRowClick,
  emptyMessage = 'No issues found matching your selected filters.',
  scrollContainerRef
}) => {
  return (
    <div className="table-scroll-area" ref={scrollContainerRef} tabIndex={0} role="region" aria-label="Issue results">
      <table className="table table-hover issue-table align-middle mb-0" aria-busy={isLoading}>
        <thead className="table-light sticky-top" style={{ zIndex: 1 }}>
          <tr className="small text-muted text-uppercase" style={{ fontSize: '0.72rem', letterSpacing: '0.4px' }}>
            <th scope="col" style={{ minWidth: '95px', width: '95px' }}>Issue ID</th>
            <th scope="col" style={{ minWidth: '160px' }}>Project</th>
            <th scope="col" style={{ minWidth: '220px' }}>Issue Title</th>
            <th scope="col" style={{ minWidth: '110px' }}>Issue Type</th>
            <th scope="col" style={{ minWidth: '110px' }}>Status</th>
            <th scope="col" style={{ minWidth: '140px' }}>Resolved By</th>
            <th scope="col" style={{ minWidth: '115px' }}>Created Date</th>
            <th scope="col" style={{ minWidth: '95px' }}>Shift</th>
          </tr>
        </thead>
        <tbody>
          {isLoading ? (
            <tr>
              <td colSpan={8} className="text-center py-5 text-muted">
                <div className="spinner-border spinner-border-sm text-primary me-2" role="status"></div>
                Loading issues...
              </td>
            </tr>
          ) : issues.length === 0 ? (
            <tr>
              <td colSpan={8} className="text-center py-5 text-muted">
                <i className="bi bi-inbox fs-2 d-block mb-1 text-secondary opacity-50"></i>
                {emptyMessage}
              </td>
            </tr>
          ) : (
            issues.map((issue) => {
              const displayProject =
                typeof issue.projectName === 'string' && issue.projectName
                  ? issue.projectName
                  : typeof issue.projectId === 'string' && issue.projectId
                    ? issue.projectId
                    : ((issue.projectName as any)?.project_name ||
                      (issue.projectId as any)?.project_name ||
                      (issue.projectName as any)?.name ||
                      '—');

              return (
                <tr
                  key={issue.id}
                  style={{ cursor: 'pointer' }}
                  onClick={() => onRowClick(issue)}
                  title="Click row to view issue details"
                >
                  <td className="text-nowrap">
                    <button
                      type="button"
                      className="issue-id-button"
                      onClick={(event) => {
                        event.stopPropagation();
                        onRowClick(issue);
                      }}
                    >
                      {issue.issueNumber || issue.id}
                    </button>
                  </td>
                  <td className="small text-navy fw-medium text-truncate" style={{ maxWidth: '180px' }} title={displayProject}>
                    {displayProject}
                  </td>
                  <td className="small text-navy fw-semibold text-truncate" style={{ maxWidth: '240px' }} title={issue.title}>
                    {issue.title}
                  </td>
                  <td>
                    <span className="small">
                      {issue.issueType || '—'}
                    </span>
                  </td>
                  <td>
                    <StatusBadge status={issue.status} size="sm" />
                  </td>
                  <td className="small text-secondary">
                    {issue.acceptedDeveloper || (
                      <span className="text-muted fst-italic">Unassigned</span>
                    )}
                  </td>
                  <td className="small text-secondary text-nowrap">
                    {issue.reportedDate || issue.resolvedDate || '—'}
                  </td>
                  <td>
                    <span className="small text-nowrap">
                      {issue.shift || '—'}
                    </span>
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
};

export default IssueTable;
