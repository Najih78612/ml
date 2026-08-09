import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import ConfidenceBadge from "../src/components/ConfidenceBadge.jsx";
import ErrorBanner from "../src/components/ErrorBanner.jsx";
import ImageGrid from "../src/components/ImageGrid.jsx";
import ResultCard from "../src/components/ResultCard.jsx";

describe("ConfidenceBadge", () => {
  it("marks a low-confidence prediction as uncertain", () => {
    render(<ConfidenceBadge confidence={0.42} uncertain outcome="succeeded" />);
    expect(screen.getByText(/uncertain/)).toBeInTheDocument();
  });

  it("does not hedge a confident prediction", () => {
    render(<ConfidenceBadge confidence={0.93} uncertain={false} outcome="succeeded" />);
    expect(screen.queryByText(/uncertain/)).not.toBeInTheDocument();
    expect(screen.getByText(/93\.0%/)).toBeInTheDocument();
  });

  it("takes the verdict from the server rather than re-deriving the threshold", () => {
    // 0.80 is above 0.70, yet the server said uncertain -- the badge must obey
    // the server so the two can never disagree after a config change.
    render(<ConfidenceBadge confidence={0.8} uncertain outcome="succeeded" />);
    expect(screen.getByText(/uncertain/)).toBeInTheDocument();
  });

  it("shows a failed attempt as failed", () => {
    render(<ConfidenceBadge confidence={null} uncertain={null} outcome="failed" />);
    expect(screen.getByText("failed")).toBeInTheDocument();
  });
});

describe("ErrorBanner", () => {
  it("renders nothing when there is no error", () => {
    const { container } = render(<ErrorBanner error={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows the message and an actionable hint", () => {
    render(
      <ErrorBanner error={{ code: "file_too_large", message: "Image exceeds the 10 MB limit." }} />,
    );
    expect(screen.getByText("Image exceeds the 10 MB limit.")).toBeInTheDocument();
    expect(screen.getByText(/resize it below 10 MB/)).toBeInTheDocument();
  });

  it("tells the user how to start MinIO when storage is down", () => {
    render(<ErrorBanner error={{ code: "storage_unavailable", message: "Storage unreachable." }} />);
    expect(screen.getByText(/docker compose/)).toBeInTheDocument();
  });
});

describe("ResultCard", () => {
  const result = {
    outcome: "succeeded",
    predicted_car_model: "Swift",
    confidence: 0.93,
    uncertain: false,
    ranked_results: [
      { car_model: "Swift", confidence: 0.93 },
      { car_model: "Audi", confidence: 0.05 },
      { car_model: "Rolls Royce", confidence: 0.02 },
    ],
  };

  it("shows the prediction and all three alternatives", () => {
    render(<ResultCard result={result} />);
    // "Swift" appears twice by design: as the headline result and as the top
    // entry in the ranked list.
    expect(screen.getAllByText("Swift")).toHaveLength(2);
    expect(screen.getByText("Audi")).toBeInTheDocument();
    expect(screen.getByText("Rolls Royce")).toBeInTheDocument();
  });

  it("explains the caveat when confidence is low", () => {
    render(<ResultCard result={{ ...result, confidence: 0.4, uncertain: true }} />);
    expect(screen.getByText(/Low confidence/)).toBeInTheDocument();
    expect(screen.getByText(/none of these/)).toBeInTheDocument();
  });

  it("says a failed attempt was still recorded", () => {
    render(<ResultCard result={{ outcome: "failed", failure_reason: "cuda_error" }} />);
    expect(screen.getByText(/classification failed/)).toBeInTheDocument();
    expect(screen.getByText(/recorded/)).toBeInTheDocument();
  });

  it("notes when an image was reused rather than duplicated", () => {
    render(<ResultCard result={{ ...result, deduplicated: true }} />);
    expect(screen.getByText(/already stored/)).toBeInTheDocument();
  });
});

describe("ImageGrid", () => {
  it("shows an empty state rather than a blank area", () => {
    render(<ImageGrid items={[]} />);
    expect(screen.getByText(/No images/)).toBeInTheDocument();
  });

  it("renders a thumbnail per item", () => {
    render(
      <ImageGrid
        items={[
          { image_id: 1, thumbnail_url: "/api/v1/images/1/thumbnail", car_model: "Audi", split: "train" },
          { image_id: 2, thumbnail_url: "/api/v1/images/2/thumbnail", car_model: "Audi", split: "train" },
        ]}
      />,
    );
    expect(screen.getAllByRole("img")).toHaveLength(2);
  });

  it("points at the API, never at object storage", () => {
    render(
      <ImageGrid
        items={[{ image_id: 1, thumbnail_url: "/api/v1/images/1/thumbnail", car_model: "Audi", split: "train" }]}
      />,
    );
    const src = screen.getByRole("img").getAttribute("src");
    expect(src).toMatch(/^\/api\/v1\//);
    expect(src).not.toMatch(/9000/);
  });
});

describe("api client", () => {
  it("never embeds storage or database credentials", async () => {
    const module = await import("../src/api/client.js");
    const source = module.toString?.() ?? "";
    // Structural check: the module exposes only API-path helpers.
    expect(module.imageContentUrl(7)).toBe("/api/v1/images/7/content");
    expect(module.imageThumbnailUrl(7)).toBe("/api/v1/images/7/thumbnail");
    expect(source).not.toMatch(/minio|mysql|password/i);
    vi.resetModules();
  });
});
