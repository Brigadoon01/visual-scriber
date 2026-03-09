"use client";

import { useState, useRef, useCallback } from "react";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { UploadZone } from "@/components/UploadZone";
import { ProgressCard } from "@/components/ProgressCard";
import { TranscriptView } from "@/components/TranscriptView";
import { ErrorCard } from "@/components/ErrorCard";
import { JobStatus, MediaType, TranscriptSegment } from "@/types";

const VIDEO_PIPELINE = [
  { label: "Upload & decode",                 threshold: 15 },
  { label: "Audio extraction",               threshold: 22 },
  { label: "Speech transcription (Whisper)", threshold: 42 },
  { label: "Speaker diarization",            threshold: 55 },
  { label: "Visual frame analysis",          threshold: 80 },
  { label: "Audio event detection",          threshold: 90 },
  { label: "Transcript assembly",            threshold: 100 },
];

const AUDIO_PIPELINE = [
  { label: "Upload & normalise",             threshold: 15 },
  { label: "Speech transcription (Whisper)", threshold: 40 },
  { label: "Speaker diarization",            threshold: 70 },
  { label: "Audio event detection",          threshold: 85 },
  { label: "Transcript assembly",            threshold: 100 },
];

export default function Home() {
  const [status,       setStatus]       = useState<JobStatus>("idle");
  const [mediaType,    setMediaType]    = useState<MediaType>(null);
  const [progress,     setProgress]     = useState(0);
  const [progressLabel,setProgressLabel]= useState("");
  const [transcript,   setTranscript]   = useState<TranscriptSegment[]>([]);
  const [error,        setError]        = useState<string | null>(null);
  const [dragOver,     setDragOver]     = useState(false);
  const [fileName,     setFileName]     = useState<string | null>(null);
  const pollingRef = useRef<NodeJS.Timeout | null>(null);

  const pollJob = useCallback((id: string) => {
    pollingRef.current = setInterval(async () => {
      try {
        const res  = await fetch(`/api/v1/transcribe/${id}/status`);
        const data = await res.json();
        if (!data.success) throw new Error(data.error?.message);

        setProgress(data.data.progress);
        setProgressLabel(data.data.stage);

        if (data.data.status === "done") {
          clearInterval(pollingRef.current!);
          setTranscript(data.data.transcript);
          setStatus("done");
        } else if (data.data.status === "error") {
          clearInterval(pollingRef.current!);
          setError(data.data.error || "Processing failed.");
          setStatus("error");
        }
      } catch (e: any) {
        clearInterval(pollingRef.current!);
        setError(e.message);
        setStatus("error");
      }
    }, 2500);
  }, []);

  const handleFile = useCallback(async (file: File) => {
    const isVideo = file.type.startsWith("video/");
    const isAudio = file.type.startsWith("audio/");

    if (!isVideo && !isAudio) {
      setError("Please upload a video or audio file.");
      return;
    }

    setFileName(file.name);
    setMediaType(isAudio ? "audio" : "video");
    setError(null);
    setTranscript([]);
    setStatus("uploading");
    setProgress(5);
    setProgressLabel("Uploading...");

    try {
      const form = new FormData();
      form.append("file", file);

      const res  = await fetch("/api/v1/transcribe", { method: "POST", body: form });
      const data = await res.json();
      if (!data.success) throw new Error(data.error?.message);

      setStatus("processing");
      setProgress(10);
      setProgressLabel("Queued for processing...");
      pollJob(data.data.jobId);
    } catch (e: any) {
      setError(e.message || "Upload failed.");
      setStatus("error");
    }
  }, [pollJob]);

  const onDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  }, [handleFile]);

  const downloadTranscript = () => {
    const text = transcript
      .map((s) =>
        `[${s.timestamp}] ${
          s.type === "visual" ? "[VISUAL] " :
          s.type === "sound"  ? "[SOUND] "  :
          s.speaker           ? `[${s.speaker}] ` : ""
        }${s.text}`
      )
      .join("\n\n");
    const blob = new Blob([text], { type: "text/plain" });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement("a");
    a.href     = url;
    a.download = `${fileName?.replace(/\.[^/.]+$/, "") ?? "transcript"}_accessible.txt`;
    a.click();
  };

  const reset = () => {
    if (pollingRef.current) clearInterval(pollingRef.current);
    setStatus("idle"); setProgress(0); setProgressLabel("");
    setTranscript([]); setError(null); setFileName(null); setMediaType(null);
  };

  const pipeline = mediaType === "audio" ? AUDIO_PIPELINE : VIDEO_PIPELINE;

  return (
    <>
      <div className="grain" aria-hidden="true" />
      <div className="layout">
        <Header />

        <main role="main" aria-live="polite">
          {/* ── UPLOAD ── */}
          {status === "idle" && (
            <UploadZone 
              onDrop={onDrop}
              handleFile={handleFile}
              dragOver={dragOver}
              setDragOver={setDragOver}
            />
          )}

          {/* ── PROGRESS ── */}
          {(status === "uploading" || status === "processing") && (
            <ProgressCard 
              mediaType={mediaType}
              fileName={fileName}
              progress={progress}
              progressLabel={progressLabel}
              pipeline={pipeline}
            />
          )}

          {/* ── TRANSCRIPT ── */}
          {status === "done" && transcript.length > 0 && (
            <TranscriptView 
              transcript={transcript}
              fileName={fileName}
              mediaType={mediaType}
              downloadTranscript={downloadTranscript}
              reset={reset}
            />
          )}

          {/* ── ERROR ── */}
          {status === "error" && (
            <ErrorCard error={error} reset={reset} />
          )}
        </main>

        <Footer />
      </div>
    </>
  );
}
