import { useEffect, useMemo, useState } from "react";
import { Link, Route, Routes, useNavigate, useParams } from "react-router-dom";

import {
  getJob,
  getJobResults,
  getJobSummary,
  initUpload,
  listJobs,
  listScenarios,
  startJob,
  uploadToS3,
} from "./api";
import {
  buildDefaultSampleCsvFile,
  DEFAULT_SAMPLE_CSV_FILE_NAME,
} from "./defaultSampleCsv";

const POLLABLE_STATUSES = new Set(["UPLOAD_PENDING", "QUEUED", "PROCESSING"]);

function Shell({ children }) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">Collateral Risk</div>
        <nav className="nav-links">
          <Link to="/">Jobs Dashboard</Link>
          <Link to="/new">New Analysis</Link>
        </nav>
      </aside>
      <main className="main-panel">{children}</main>
    </div>
  );
}

function DashboardPage() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadJobs() {
    setLoading(true);
    setError("");
    try {
      const data = await listJobs();
      setJobs(data.jobs || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadJobs();
  }, []);

  return (
    <Shell>
      <div className="page-header">
        <div>
          <h1>Jobs Dashboard</h1>
          <p>Recent uploads, statuses, and risk summary snippets.</p>
        </div>
        <button className="button subtle" onClick={loadJobs}>
          Refresh
        </button>
      </div>

      {loading ? <div className="empty-state">Loading jobs...</div> : null}
      {error ? <div className="error-banner">{error}</div> : null}

      {!loading && !jobs.length ? (
        <div className="empty-state">No jobs yet. Start a new analysis.</div>
      ) : null}

      <div className="job-grid">
        {jobs.map((job) => (
          <Link className="job-card" key={job.job_id} to={`/jobs/${job.job_id}`}>
            <div className="job-card-top">
              <span className={`status-pill ${job.status?.toLowerCase()}`}>
                {job.status}
              </span>
              <span className="muted">{job.scenario_id}</span>
            </div>
            <h2>{job.file_name || job.job_id}</h2>
            <p className="muted">{job.created_at}</p>
            {job.summary_excerpt ? (
              <div className="summary-snippet">
                <div>
                  <span>Records</span>
                  <strong>{job.summary_excerpt.total_records}</strong>
                </div>
                <div>
                  <span>Weighted Risk</span>
                  <strong>{job.summary_excerpt.average_risk_score}</strong>
                </div>
                <div>
                  <span>High Risk</span>
                  <strong>{job.summary_excerpt.high_risk_count}</strong>
                </div>
              </div>
            ) : (
              <div className="summary-snippet muted">Summary available after processing.</div>
            )}
          </Link>
        ))}
      </div>
    </Shell>
  );
}

function NewAnalysisPage() {
  const navigate = useNavigate();
  const [scenarios, setScenarios] = useState([]);
  const [scenarioId, setScenarioId] = useState("");
  const [file, setFile] = useState(null);
  const [statusText, setStatusText] = useState("");
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);

  useEffect(() => {
    async function loadScenarios() {
      try {
        const data = await listScenarios();
        setScenarios(data.scenarios || []);
        if (data.scenarios?.[0]?.scenario_id) {
          setScenarioId(data.scenarios[0].scenario_id);
        }
      } catch (err) {
        setError(err.message);
      }
    }
    loadScenarios();
  }, []);

  function handleUseDefaultSample() {
    setFile(buildDefaultSampleCsvFile());
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file || !scenarioId) {
      setError("Choose a scenario and a CSV file.");
      return;
    }

    setWorking(true);
    setError("");

    try {
      setStatusText("Initializing upload...");
      const uploadInit = await initUpload({
        file_name: file.name,
        scenario_id: scenarioId,
        content_type: file.type || "text/csv",
      });

      setStatusText("Uploading file to S3...");
      await uploadToS3(uploadInit.upload_url, file, uploadInit.headers);

      setStatusText("Starting async job...");
      await startJob(uploadInit.job_id);

      navigate(`/jobs/${uploadInit.job_id}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setWorking(false);
      setStatusText("");
    }
  }

  return (
    <Shell>
      <div className="page-header">
        <div>
          <h1>New Analysis</h1>
          <p>Upload a property and loan tape, select a scenario, and start scoring.</p>
        </div>
      </div>

      <form className="form-panel" onSubmit={handleSubmit}>
        <label>
          <span>Scenario</span>
          <select
            value={scenarioId}
            onChange={(event) => setScenarioId(event.target.value)}
          >
            <option value="">Select a scenario</option>
            {scenarios.map((scenario) => (
              <option key={scenario.scenario_id} value={scenario.scenario_id}>
                {scenario.display_name || scenario.scenario_id}
              </option>
            ))}
          </select>
        </label>

        <label>
          <span>CSV Upload</span>
          <div className="upload-row">
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => setFile(event.target.files?.[0] || null)}
            />
            <button
              type="button"
              className="button subtle"
              onClick={handleUseDefaultSample}
            >
              Use Built-in Sample
            </button>
          </div>
          <div className="muted">
            {file
              ? `Selected: ${file.name}`
              : `No file selected. Built-in option: ${DEFAULT_SAMPLE_CSV_FILE_NAME}`}
          </div>
        </label>

        {statusText ? <div className="info-banner">{statusText}</div> : null}
        {error ? <div className="error-banner">{error}</div> : null}

        <button className="button primary" disabled={working}>
          {working ? "Working..." : "Start Analysis"}
        </button>
      </form>
    </Shell>
  );
}

function SummaryCards({ summary }) {
  const cards = [
    ["Total Records", summary.total_records],
    ["Total Loan Amount", `$${Number(summary.total_loan_amount).toLocaleString()}`],
    ["Total Appraised Value", `$${Number(summary.total_appraised_value).toLocaleString()}`],
    ["Average Risk", summary.average_risk_score],
    ["High Risk Count", summary.high_risk_count],
  ];

  return (
    <div className="summary-cards">
      {cards.map(([label, value]) => (
        <div className="metric-card" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}

function JobDetailPage() {
  const { jobId } = useParams();
  const [job, setJob] = useState(null);
  const [summary, setSummary] = useState(null);
  const [results, setResults] = useState([]);
  const [nextCursor, setNextCursor] = useState("");
  const [riskFlag, setRiskFlag] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function loadJob() {
    try {
      const data = await getJob(jobId);
      setJob(data.job);
      return data.job;
    } catch (err) {
      setError(err.message);
      return null;
    }
  }

  async function loadCompletedArtifacts(selectedRiskFlag = riskFlag, cursor = "") {
    try {
      const [summaryData, resultsData] = await Promise.all([
        getJobSummary(jobId),
        getJobResults(jobId, { limit: 20, riskFlag: selectedRiskFlag, cursor }),
      ]);
      setSummary(summaryData.summary);
      if (cursor) {
        setResults((current) => [...current, ...(resultsData.items || [])]);
      } else {
        setResults(resultsData.items || []);
      }
      setNextCursor(resultsData.next_cursor || "");
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    let intervalId;

    async function load() {
      setLoading(true);
      const currentJob = await loadJob();
      if (currentJob?.status === "COMPLETED") {
        await loadCompletedArtifacts("");
      } else if (currentJob && POLLABLE_STATUSES.has(currentJob.status)) {
        intervalId = window.setInterval(async () => {
          const refreshed = await loadJob();
          if (refreshed?.status === "COMPLETED") {
            window.clearInterval(intervalId);
            await loadCompletedArtifacts("");
          }
        }, 4000);
      }
      setLoading(false);
    }

    load();
    return () => {
      if (intervalId) {
        window.clearInterval(intervalId);
      }
    };
  }, [jobId]);

  const countsByFlag = useMemo(() => {
    if (!summary?.counts_by_risk_flag) {
      return [];
    }
    return Object.entries(summary.counts_by_risk_flag);
  }, [summary]);

  return (
    <Shell>
      <div className="page-header">
        <div>
          <h1>Job Detail</h1>
          <p>{jobId}</p>
        </div>
        {job ? (
          <span className={`status-pill ${job.status?.toLowerCase()}`}>{job.status}</span>
        ) : null}
      </div>

      {loading ? <div className="empty-state">Loading job...</div> : null}
      {error ? <div className="error-banner">{error}</div> : null}

      {job && !loading ? (
        <div className="detail-layout">
          <section className="detail-panel">
            <h2>Job Metadata</h2>
            <div className="metadata-grid">
              <div><span>Scenario</span><strong>{job.scenario_id}</strong></div>
              <div><span>File</span><strong>{job.file_name}</strong></div>
              <div><span>Created</span><strong>{job.created_at}</strong></div>
              <div><span>Updated</span><strong>{job.updated_at}</strong></div>
            </div>
            {job.artifacts?.detail_download_url ? (
              <div className="download-row">
                <a className="button subtle" href={job.artifacts.detail_download_url}>
                  Download Detail CSV
                </a>
                <a className="button subtle" href={job.artifacts.summary_download_url}>
                  Download Summary JSON
                </a>
              </div>
            ) : null}
          </section>

          {summary ? (
            <>
              <section className="detail-panel">
                <h2>Portfolio Summary</h2>
                <SummaryCards summary={summary} />
              </section>

              <section className="detail-panel">
                <h2>Risk Flags</h2>
                <div className="band-grid">
                  {countsByFlag.map(([flag, count]) => (
                    <div className="band-card" key={flag}>
                      <span>{flag}</span>
                      <strong>{count}</strong>
                    </div>
                  ))}
                </div>
              </section>

              <section className="detail-panel">
                <div className="panel-row">
                  <h2>Property Drilldown</h2>
                  <select
                    value={riskFlag}
                    onChange={async (event) => {
                      const nextFlag = event.target.value;
                      setRiskFlag(nextFlag);
                      await loadCompletedArtifacts(nextFlag);
                    }}
                  >
                    <option value="">All risk flags</option>
                    <option value="Normal">Normal</option>
                    <option value="Elevated">Elevated</option>
                    <option value="High Risk">High Risk</option>
                  </select>
                </div>

                <div className="results-table">
                  <div className="results-header">
                    <span>Property</span>
                    <span>State</span>
                    <span>Risk Flag</span>
                    <span>Score</span>
                    <span>LTV</span>
                    <span>Driver</span>
                  </div>
                  {results.map((item) => (
                    <div className="results-row" key={item.result_id}>
                      <span>{item.property_id}</span>
                      <span>{item.address_state}</span>
                      <span>{item.risk_flag}</span>
                      <span>{item.risk_score}</span>
                      <span>{Number(item.ltv).toLocaleString()}%</span>
                      <span>{item.driver_reason}</span>
                    </div>
                  ))}
                </div>

                {nextCursor ? (
                  <button
                    className="button subtle"
                    onClick={() => loadCompletedArtifacts(riskFlag, nextCursor)}
                  >
                    Load More
                  </button>
                ) : null}
              </section>
            </>
          ) : (
            <section className="detail-panel">
              <h2>Processing Status</h2>
              <div className="empty-state">
                {job?.status === "FAILED"
                  ? job.failure_reason || "Job failed."
                  : "Summary and results will appear after processing completes."}
              </div>
            </section>
          )}
        </div>
      ) : null}
    </Shell>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/" element={<DashboardPage />} />
      <Route path="/new" element={<NewAnalysisPage />} />
      <Route path="/jobs/:jobId" element={<JobDetailPage />} />
    </Routes>
  );
}
