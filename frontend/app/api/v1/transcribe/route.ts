/**
 * /api/v1/transcribe — Next.js route handler
 * Acts as a thin proxy to the FastAPI backend.
 * Keeps BACKEND_URL private (never exposed to client).
 *
 * For large file uploads in production:
 * - Increase Next.js bodyParser size limit or bypass entirely
 * - Or generate a presigned S3 URL and upload directly from browser
 */

import { NextRequest, NextResponse } from "next/server";

const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export async function POST(req: NextRequest) {
  try {
    const formData = await req.formData();

    const backendRes = await fetch(`${BACKEND_URL}/api/v1/transcribe`, {
      method: "POST",
      body: formData,
      // Do NOT set Content-Type — fetch sets it with the boundary automatically
    });

    const data = await backendRes.json();
    return NextResponse.json(data, { status: backendRes.status });
  } catch (err: any) {
    return NextResponse.json({
      success: false,
      error: { code: "PROXY_ERROR", message: err.message },
    }, { status: 502 });
  }
}
