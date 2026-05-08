const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").trim().replace(/\/$/, "");

async function apiFetch(path, options = {}) {
  if (!API_BASE_URL) {
    throw new Error("VITE_API_BASE_URL is not set in the frontend .env file.");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const text = await response.text();
  const data = text ? JSON.parse(text) : {};
  if (!response.ok) {
    throw new Error(data.message || "Request failed.");
  }
  return data;
}

export function listScenarios() {
  return apiFetch("/scenarios");
}

export function initUpload(payload) {
  return apiFetch("/uploads/init", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function uploadToS3(uploadUrl, file, headers) {
  const response = await fetch(uploadUrl, {
    method: "PUT",
    headers,
    body: file,
  });
  if (!response.ok) {
    const text = await response.text();
    let message = "Failed to upload file.";
    if (text) {
      try {
        const data = JSON.parse(text);
        message = data.message || message;
      } catch {
        message = text;
      }
    }
    throw new Error(message);
  }
}

export function startJob(jobId) {
  return apiFetch(`/jobs/${jobId}/start`, {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function listJobs() {
  return apiFetch("/jobs");
}

export function getJob(jobId) {
  return apiFetch(`/jobs/${jobId}`);
}

export function getJobSummary(jobId) {
  return apiFetch(`/jobs/${jobId}/summary`);
}

export function getJobResults(jobId, params = {}) {
  const search = new URLSearchParams();
  if (params.limit) {
    search.set("limit", params.limit);
  }
  if (params.cursor) {
    search.set("cursor", params.cursor);
  }
  if (params.riskFlag) {
    search.set("risk_flag", params.riskFlag);
  }
  const suffix = search.toString() ? `?${search.toString()}` : "";
  return apiFetch(`/jobs/${jobId}/results${suffix}`);
}
