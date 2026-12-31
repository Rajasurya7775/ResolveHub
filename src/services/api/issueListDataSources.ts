import { AdditionalIssueDashboard } from '../../config/roleConfig';
import { FetchIssuesParams, PaginatedIssuesResponse } from '../../types/issue';
import { User } from '../../types/user';
import { ApiResponse } from './apiClient';
import {
  apiFetchMyIssues,
  apiFetchDeveloperMyIssues,
  apiFetchSupporterAssignedIssues,
  apiFetchPreviousIssues,
  apiFetchMyIssuesProjects,
  apiFetchPreviousIssuesProjects
} from './issueService';

type ExistingIssueScope = 'my-issues' | 'previous-issues';

// This is the existing frontend model, not an assumed backend response schema.
// Service adapters translate backend responses into this model.
export interface IssueListDataSource {
  fetchIssues: (params: FetchIssuesParams, currentUser: User) => Promise<ApiResponse<PaginatedIssuesResponse>>;
  fetchProjects: (currentUser: User) => Promise<ApiResponse<string[]>>;
  detailsScope: ExistingIssueScope;
}

const existingSources: Record<ExistingIssueScope, IssueListDataSource> = {
  'my-issues': {
    fetchIssues: apiFetchMyIssues,
    fetchProjects: apiFetchMyIssuesProjects,
    detailsScope: 'my-issues'
  },
  'previous-issues': {
    fetchIssues: apiFetchPreviousIssues,
    fetchProjects: apiFetchPreviousIssuesProjects,
    detailsScope: 'previous-issues'
  }
};

// Keep each role dashboard on its own endpoint; the backend scopes results
// using the authenticated user rather than a client-supplied owner ID.
export const additionalIssueSources: Record<AdditionalIssueDashboard, IssueListDataSource | null> = {
  'support-assigned': {
    fetchIssues: apiFetchSupporterAssignedIssues,
    fetchProjects: apiFetchMyIssuesProjects,
    detailsScope: 'my-issues'
  },
  'developer-my': {
    fetchIssues: apiFetchDeveloperMyIssues,
    fetchProjects: apiFetchMyIssuesProjects,
    detailsScope: 'my-issues'
  }
};

export function getIssueListDataSource(
  scope: ExistingIssueScope,
  dashboard?: AdditionalIssueDashboard
): IssueListDataSource | null {
  return dashboard ? additionalIssueSources[dashboard] : existingSources[scope];
}
