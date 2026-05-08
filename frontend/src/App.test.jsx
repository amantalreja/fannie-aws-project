import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { expect, test, vi } from "vitest";

import App from "./App";


function mockFetchSequence(responses) {
  global.fetch = vi.fn();
  responses.forEach((payload) => {
    global.fetch.mockResolvedValueOnce({
      ok: true,
      text: async () => JSON.stringify(payload),
    });
  });
}


test("dashboard renders recent jobs", async () => {
  mockFetchSequence([
    {
      jobs: [
        {
          job_id: "job-1",
          status: "COMPLETED",
          scenario_id: "simple-baseline",
          file_name: "portfolio.csv",
          created_at: "2026-05-06T00:00:00Z",
          summary_excerpt: {
            total_records: 3,
            average_risk_score: 62,
            high_risk_count: 2,
          },
        },
      ],
    },
  ]);

  render(
    <MemoryRouter initialEntries={["/"]}>
      <App />
    </MemoryRouter>
  );

  expect(await screen.findByText("portfolio.csv")).toBeInTheDocument();
  expect(screen.getByText("COMPLETED")).toBeInTheDocument();
});


test("new analysis loads scenarios", async () => {
  mockFetchSequence([
    {
      scenarios: [
        { scenario_id: "simple-baseline", display_name: "Simple Baseline" },
      ],
    },
  ]);

  render(
    <MemoryRouter initialEntries={["/new"]}>
      <App />
    </MemoryRouter>
  );

  expect(await screen.findByText("Simple Baseline")).toBeInTheDocument();
});


test("new analysis can select the built-in sample csv", async () => {
  mockFetchSequence([
    {
      scenarios: [
        { scenario_id: "simple-baseline", display_name: "Simple Baseline" },
      ],
    },
  ]);

  render(
    <MemoryRouter initialEntries={["/new"]}>
      <App />
    </MemoryRouter>
  );

  await screen.findByText("Simple Baseline");
  fireEvent.click(screen.getByRole("button", { name: "Use Built-in Sample" }));

  expect(await screen.findByText("Selected: sample_property_tape.csv")).toBeInTheDocument();
});


test("job detail renders summary and results", async () => {
  mockFetchSequence([
    {
      job: {
        job_id: "job-1",
        status: "COMPLETED",
        scenario_id: "simple-baseline",
        file_name: "portfolio.csv",
        created_at: "2026-05-06T00:00:00Z",
        updated_at: "2026-05-06T00:10:00Z",
        artifacts: {},
      },
    },
    {
      summary: {
        total_records: 2,
        total_loan_amount: 500000,
        total_appraised_value: 800000,
        average_risk_score: 61,
        high_risk_count: 1,
        counts_by_risk_flag: { Normal: 1, "High Risk": 1 },
      },
    },
    {
      items: [
        {
          result_id: "000001#PROP-1",
          property_id: "PROP-1",
          address_state: "FL",
          risk_flag: "High Risk",
          risk_score: 80,
          ltv: 86,
          driver_reason: "High LTV and low FICO",
        },
      ],
      next_cursor: null,
    },
  ]);

  render(
    <MemoryRouter initialEntries={["/jobs/job-1"]}>
      <App />
    </MemoryRouter>
  );

  expect(await screen.findByText("Portfolio Summary")).toBeInTheDocument();
  expect(screen.getByText("PROP-1")).toBeInTheDocument();
  expect(screen.getAllByText("High Risk").length).toBeGreaterThan(0);
});
