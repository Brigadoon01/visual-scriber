export type TranscriptSegment = {
  timestamp: string;
  type: "speech" | "visual" | "sound" | "speaker";
  speaker?: string;
  text: string;
};

export type JobStatus = "idle" | "uploading" | "processing" | "done" | "error";
export type MediaType = "video" | "audio" | null;
