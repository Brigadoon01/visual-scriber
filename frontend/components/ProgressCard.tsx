import React from 'react';
import { MediaType } from '@/types';

interface ProgressCardProps {
  mediaType: MediaType;
  fileName: string | null;
  progress: number;
  progressLabel: string;
  pipeline: { label: string; threshold: number }[];
}

export function ProgressCard({ mediaType, fileName, progress, progressLabel, pipeline }: ProgressCardProps) {
  return (
    <div className="progress-card" role="status" aria-label={`Processing: ${progressLabel}`}>
      {mediaType && (
        <div className={`media-badge ${mediaType}`} aria-label={`File type: ${mediaType}`}>
          {mediaType === "audio" ? "♪" : "▶"} {mediaType}
        </div>
      )}
      <p className="progress-stage">Processing Pipeline</p>
      <h2 className="progress-title">{fileName}</h2>
      <p className="progress-desc">{progressLabel || "Preparing your file..."}</p>

      <div className="progress-bar-wrap" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
        <div className="progress-bar-fill" style={{ width: `${progress}%` }} />
      </div>
      <p className="progress-pct">{progress}%</p>

      <div className="pipeline-steps" aria-label="Processing stages">
        {pipeline.map((step) => (
          <div key={step.label} className="pipeline-step">
            <div
              className={`step-dot${progress >= step.threshold ? " done" : progress >= step.threshold - 20 ? " active" : ""}`}
              aria-hidden="true"
            />
            <span>{step.label}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
