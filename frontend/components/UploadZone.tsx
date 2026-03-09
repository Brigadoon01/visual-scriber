import React, { useRef } from 'react';
import { MediaType } from '@/types';

interface UploadZoneProps {
  onDrop: (e: React.DragEvent) => void;
  handleFile: (file: File) => void;
  dragOver: boolean;
  setDragOver: (over: boolean) => void;
}

export function UploadZone({ onDrop, handleFile, dragOver, setDragOver }: UploadZoneProps) {
  const fileRef = useRef<HTMLInputElement>(null);

  return (
    <div
      className={`upload-zone${dragOver ? " drag-over" : ""}`}
      onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
      onDragLeave={() => setDragOver(false)}
      onDrop={onDrop}
      onClick={() => fileRef.current?.click()}
      role="button" tabIndex={0}
      aria-label="Upload video or audio file. Drag and drop or click to browse."
      onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()}
    >
      <input
        ref={fileRef} type="file"
        accept="video/*,audio/*"
        aria-label="Media file input"
        onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
      />
      <div className="upload-icon" aria-hidden="true">◉</div>
      <p className="upload-title">Drop your file here</p>
      <p className="upload-hint">Video or audio — up to 2GB</p>

      <div className="format-pills" aria-label="Supported formats">
        {["MP4","MOV","MKV","WEBM"].map(f => <span key={f} className="pill video">{f}</span>)}
        {["MP3","WAV","FLAC","AAC","OGG","M4A"].map(f => <span key={f} className="pill audio">{f}</span>)}
      </div>

      <button
        className="btn-primary" type="button"
        onClick={(e) => { e.stopPropagation(); fileRef.current?.click(); }}
      >
        Browse Files
      </button>
    </div>
  );
}
