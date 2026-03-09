import React from 'react';
import { TranscriptSegment, MediaType } from '@/types';

interface TranscriptViewProps {
  transcript: TranscriptSegment[];
  fileName: string | null;
  mediaType: MediaType;
  downloadTranscript: () => void;
  reset: () => void;
}

export function TranscriptView({ transcript, fileName, mediaType, downloadTranscript, reset }: TranscriptViewProps) {
  const segmentBg = (type: TranscriptSegment["type"]) => ({
    speech: "#eef5ee", visual: "#fffbeb", sound: "#eef2ff", speaker: "#fef2f2",
  }[type] ?? "#f5f5f5");

  const segmentAccent = (type: TranscriptSegment["type"]) => ({
    speech: "#166534", visual: "#92400e", sound: "#1e3a8a", speaker: "#991b1b",
  }[type] ?? "#555");

  const segmentLabel = (seg: TranscriptSegment) =>
    seg.type === "visual" ? "Visual" :
    seg.type === "sound"  ? "Sound"  :
    seg.speaker           ? seg.speaker.replace("SPEAKER_", "Spkr ") : "Speech";

  return (
    <section aria-label="Accessible transcript">
      <div className="transcript-header">
        <div>
          <h2 className="transcript-title">Accessible Transcript</h2>
          <p className="transcript-meta">{fileName} · {transcript.length} segments</p>
        </div>
        <div className="actions">
          <button className="btn-primary" onClick={downloadTranscript} aria-label="Download transcript">
            ↓ Download .txt
          </button>
          <button className="btn-secondary" onClick={reset}>New File</button>
        </div>
      </div>

      <div className="legend" role="note" aria-label="Transcript legend">
        {[
          { label: "Speech",  color: "#bbf7d0" },
          ...(mediaType === "video" ? [{ label: "Visual", color: "#fde68a" }] : []),
          { label: "Sound",   color: "#c7d2fe" },
          { label: "Speaker", color: "#fecaca" },
        ].map((l) => (
          <div key={l.label} className="legend-item">
            <span className="legend-dot" style={{ background: l.color }} aria-hidden="true" />
            {l.label}
          </div>
        ))}
      </div>

      <div className="segments" role="log" aria-label="Transcript segments">
        {transcript.map((seg, i) => (
          <article
            key={i} className="segment"
            aria-label={`${seg.timestamp} — ${segmentLabel(seg)}: ${seg.text}`}
          >
            <span className="seg-time">{seg.timestamp}</span>
            <span className="seg-type" style={{ background: segmentBg(seg.type), color: segmentAccent(seg.type) }}>
              {segmentLabel(seg)}
            </span>
            <span className="seg-text" style={{ background: segmentBg(seg.type) }}>
              {seg.text}
            </span>
          </article>
        ))}
      </div>
    </section>
  );
}
