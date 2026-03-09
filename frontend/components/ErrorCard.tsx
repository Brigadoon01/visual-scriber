import React from 'react';

interface ErrorCardProps {
  error: string | null;
  reset: () => void;
}

export function ErrorCard({ error, reset }: ErrorCardProps) {
  return (
    <div className="error-card" role="alert">
      <p className="error-title">Something went wrong</p>
      <p>{error || "An unexpected error occurred. Please try again."}</p>
      <br />
      <button className="btn-secondary" onClick={reset}>Try Again</button>
    </div>
  );
}
