import React from 'react';

export interface IssueTableFiltersProps {
  searchTerm: string;
  onSearchChange: (val: string) => void;
  projectFilter: string;
  onProjectChange: (val: string) => void;
  projectOptions: string[];
  typeFilter: string;
  onTypeChange: (val: string) => void;
  dateFilter: string;
  onDateChange: (val: string) => void;
  shiftFilter: string;
  onShiftChange: (val: string) => void;
  statusFilter: string;
  onStatusChange: (val: string) => void;
  onClearFilters: () => void;
  onExportCsv?: () => void;
  isExporting?: boolean;
}

export const IssueTableFilters: React.FC<IssueTableFiltersProps> = ({
  searchTerm,
  onSearchChange,
  projectFilter,
  onProjectChange,
  projectOptions,
  typeFilter,
  onTypeChange,
  dateFilter,
  onDateChange,
  shiftFilter,
  onShiftChange,
  statusFilter,
  onStatusChange,
  onClearFilters,
  onExportCsv,
  isExporting = false
}) => {
  return (
    <div className="issue-filter-panel">
      <div className="issue-filter-grid">
        {/* Filter 1: Issue ID / Title */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-searchTerm">Search</label>
          <div className="input-group input-group-sm">
            <span
              className="input-group-text text-secondary"
            >
              <i className="bi bi-search"></i>
            </span>
            <input
              type="text"
              className="form-control filter-control-sm"
              placeholder="ID or title"
              id="issue-filter-searchTerm"
              value={searchTerm}
              onChange={(e) => onSearchChange(e.target.value)}
            />
          </div>
        </div>

        {/* Filter 2: Project */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-projectFilter">Project</label>
          <select
            className="form-select filter-control-sm"
            id="issue-filter-projectFilter"
            value={projectFilter}
            onChange={(e) => onProjectChange(e.target.value)}
          >
            <option value="All">All Projects</option>
            {projectOptions.map((proj) => {
              const projName =
                typeof proj === 'string'
                  ? proj
                  : (proj as any)?.project_name || (proj as any)?.name || String(proj);
              return (
                <option key={projName} value={projName}>
                  {projName}
                </option>
              );
            })}
          </select>
        </div>

        {/* Filter 3: Issue Type */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-typeFilter">Issue Type</label>
          <select
            className="form-select filter-control-sm"
            id="issue-filter-typeFilter"
            value={typeFilter}
            onChange={(e) => onTypeChange(e.target.value)}
          >
            <option value="All">All Types</option>
            <option value="Front-end">Front-end</option>
            <option value="Backend">Backend</option>
            <option value="Database">Database</option>
            <option value="Hardware">Hardware</option>
            <option value="Others">Others</option>
          </select>
        </div>

        {/* Filter 4: Date */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-dateFilter">Date</label>
          <input
            type="date"
            className="form-control filter-control-sm"
            id="issue-filter-dateFilter"
            value={dateFilter}
            onChange={(e) => onDateChange(e.target.value)}
          />
        </div>

        {/* Filter 5: Shift */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-shiftFilter">Shift</label>
          <select
            className="form-select filter-control-sm"
            id="issue-filter-shiftFilter"
            value={shiftFilter}
            onChange={(e) => onShiftChange(e.target.value)}
          >
            <option value="All">All</option>
            <option value="Shift-A">Shift-A</option>
            <option value="Shift-B">Shift-B</option>
            <option value="Shift-C">Shift-C</option>
            <option value="General">General</option>
          </select>
        </div>

        {/* Filter 6: Status */}
        <div className="issue-filter-field">
          <label className="filter-label-sm" htmlFor="issue-filter-statusFilter">Status</label>
          <select
            className="form-select filter-control-sm"
            id="issue-filter-statusFilter"
            value={statusFilter}
            onChange={(e) => onStatusChange(e.target.value)}
          >
            <option value="All">All</option>
            <option value="Open">Open</option>
            <option value="In progress">In Progress</option>
            <option value="Resolved">Resolved</option>
            <option value="On Hold">On Hold</option>
            <option value="Escalated">Escalated</option>
          </select>
        </div>

        {/* Action Buttons: Reset & CSV */}
        <div className="issue-filter-actions">
          <button
            type="button"
            className="btn btn-outline-secondary btn-sm filter-control-sm px-2.5 flex-grow-1 d-flex align-items-center justify-content-center gap-1"
            onClick={onClearFilters}
            title="Reset all filters"
          >
            <i className="bi bi-x-circle"></i>
            <span>Reset</span>
          </button>

          {onExportCsv && (
            <button
              type="button"
              className="btn btn-outline-secondary btn-sm filter-control-sm d-flex align-items-center gap-2"
              onClick={onExportCsv}
              title="Export visible issues to CSV"
              disabled={isExporting}
            >
              <i className="bi bi-download" aria-hidden="true"></i>
              <span>Export CSV</span>
            </button>
          )}
        </div>
      </div>
    </div>
  );
};

export default IssueTableFilters;
