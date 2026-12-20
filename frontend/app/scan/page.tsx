"use client";

import { useEffect, useRef, useState } from "react";
import { Camera, CheckCircle2, QrCode, ScanLine } from "lucide-react";
import { Html5Qrcode } from "html5-qrcode";
import AppShell from "../components/AppShell";
import { apiFetch } from "../../lib/api";
import { verifyRunDelivery, verifyRunPickup } from "../../lib/dispatch";

interface ParcelQrPayload {
  run_id?: string;
  pickup_otp?: string;
  delivery_pin?: string;
  parcel_id?: string;
  qr_token?: string;
}

function readQrPayload(value: string): ParcelQrPayload {
  const trimmed = value.trim();
  if (!trimmed.startsWith("{")) return { qr_token: trimmed };
  const parsed: unknown = JSON.parse(trimmed);
  if (typeof parsed !== "object" || parsed === null) {
    throw new Error("The QR payload is not valid.");
  }
  const payload = parsed as Record<string, unknown>;
  const result: ParcelQrPayload = {};
  for (const key of ["run_id", "pickup_otp", "delivery_pin", "parcel_id", "qr_token"] as const) {
    const item = payload[key];
    if (item !== undefined && typeof item !== "string") {
      throw new Error("The QR payload contains an invalid verification field.");
    }
    if (typeof item === "string" && item.trim()) result[key] = item.trim();
  }
  if (!result.run_id && !result.parcel_id && !result.qr_token && !result.pickup_otp && !result.delivery_pin) {
    throw new Error("The QR code does not contain a supported handoff code.");
  }
  return result;
}

export default function Scan() {
  const [mode, setMode] = useState<"pickup" | "delivery">("pickup");
  const [recordType, setRecordType] = useState<"run" | "parcel">("run");
  const [qrValue, setQrValue] = useState("");
  const [recordId, setRecordId] = useState("");
  const [actualQuantity, setActualQuantity] = useState(1);
  const [cameraActive, setCameraActive] = useState(false);
  const [startingCamera, setStartingCamera] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const scannerRef = useRef<Html5Qrcode | null>(null);
  const cameraRunningRef = useRef(false);

  useEffect(
    () => () => {
      const scanner = scannerRef.current;
      if (scanner && cameraRunningRef.current) {
        void scanner.stop().catch((stopError: unknown) => {
          console.error("Could not stop the QR camera during cleanup.", stopError);
        });
      }
    },
    []
  );

  async function stopCamera() {
    const scanner = scannerRef.current;
    if (!scanner) return;
    try {
      if (cameraRunningRef.current) await scanner.stop();
      cameraRunningRef.current = false;
      setCameraActive(false);
      scanner.clear();
      scannerRef.current = null;
    } catch (stopError) {
      setError(
        stopError instanceof Error
          ? `The camera could not be stopped: ${stopError.message}`
          : "The camera could not be stopped."
      );
    }
  }

  async function startCamera() {
    setError("");
    setNotice("");
    setStartingCamera(true);
    const scanner = new Html5Qrcode("parcel-scanner");
    scannerRef.current = scanner;
    try {
      await scanner.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 240, height: 240 } },
        (text) => {
          setQrValue(text);
          setError("");
          setNotice("QR code captured. Verify it to record the handoff.");
          try {
            const payload = readQrPayload(text);
            setRecordId(payload.run_id ?? payload.parcel_id ?? "");
          } catch (scanError) {
            setError(
              scanError instanceof Error
                ? scanError.message
                : "The scanned code could not be read."
            );
          }
          void stopCamera();
        },
        () => {}
      );
      cameraRunningRef.current = true;
      setCameraActive(true);
    } catch (cameraError) {
      scannerRef.current = null;
      setError(
        cameraError instanceof Error
          ? `Camera unavailable: ${cameraError.message}`
          : "Camera unavailable. Check your browser permissions."
      );
    } finally {
      setStartingCamera(false);
    }
  }

  async function verifyCode(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    let payload: ParcelQrPayload;
    try {
      payload = readQrPayload(qrValue);
    } catch (parseError) {
      setError(parseError instanceof Error ? parseError.message : "The QR code is invalid.");
      return;
    }

    if (!Number.isInteger(actualQuantity) || actualQuantity < 0) {
      setError("Quantity must be a whole number of zero or more.");
      return;
    }

    setVerifying(true);
    try {
      if (recordType === "run") {
        const runId = payload.run_id ?? recordId.trim();
        const code = mode === "pickup"
          ? payload.pickup_otp ?? payload.qr_token
          : payload.delivery_pin ?? payload.qr_token;
        if (!runId) throw new Error("Enter the dispatch run ID or scan its handoff QR.");
        if (!code) throw new Error(mode === "pickup" ? "Enter the pickup OTP." : "Enter the delivery PIN.");
        if (mode === "pickup") {
          await verifyRunPickup(runId, { otp: code, actual_quantity: actualQuantity });
        } else {
          await verifyRunDelivery(runId, {
            pin: code,
            actual_received_quantity: actualQuantity,
          });
        }
      } else {
        const parcelToken = payload.qr_token;
        const parcelId = payload.parcel_id ?? recordId.trim();
        if (!parcelToken) throw new Error("Enter or scan a parcel QR token.");
        if (mode === "delivery" && !parcelId) {
          throw new Error("Enter the parcel ID or scan a QR payload containing its ID.");
        }
        const endpoint =
          mode === "pickup"
            ? "/v1/parcels/verify-pickup"
            : `/v1/parcels/${encodeURIComponent(parcelId)}/verify-delivery`;
        const body =
          mode === "pickup"
            ? { qr_token: parcelToken, actual_quantity: actualQuantity }
            : { qr_token: parcelToken, actual_received_quantity: actualQuantity };
        const response = await apiFetch(endpoint, {
          method: "POST",
          body: JSON.stringify(body),
        });
        const responseBody = await response.json().catch(() => null);
        if (!response.ok || !responseBody?.success) {
          throw new Error(
            responseBody?.error?.message ??
              responseBody?.detail ??
              `Verification failed (${response.status}).`
          );
        }
      }
      setNotice(
        mode === "pickup"
          ? `${recordType === "run" ? "Run" : "Parcel"} pickup verified. The handoff is now marked as collected.`
          : `${recordType === "run" ? "Run" : "Parcel"} delivery verified. The handoff is complete.`
      );
    } catch (verifyError) {
      setError(
        verifyError instanceof Error
          ? verifyError.message
          : "Verification failed. Please try again."
      );
    } finally {
      setVerifying(false);
    }
  }

  return (
    <AppShell>
      <div className="mx-auto max-w-4xl">
        <p className="eyebrow">Custody verification</p>
        <h1 className="mt-1 text-3xl font-extrabold">Scan parcel QR</h1>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Start the camera only when you’re ready, or enter a code manually.
        </p>

        <div className="mt-6 grid gap-5 lg:grid-cols-[minmax(0,1.05fr)_minmax(320px,0.95fr)]">
          <section className="card p-5 sm:p-6" aria-label="Camera QR scanner">
            <div className="qr-scanner-frame">
              <div id="parcel-scanner" className="qr-scanner-viewport">
                {!cameraActive && !startingCamera && (
                  <div className="qr-scanner-placeholder">
                    <span><ScanLine className="h-8 w-8" aria-hidden="true" /></span>
                    <p>Camera scanner is off</p>
                  </div>
                )}
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-3">
              {cameraActive ? (
                <button type="button" className="btn-secondary" onClick={() => void stopCamera()}>
                  Stop Camera
                </button>
              ) : (
                <button
                  type="button"
                  className="btn-primary"
                  disabled={startingCamera}
                  onClick={() => void startCamera()}
                >
                  <Camera className="h-4 w-4" aria-hidden="true" />
                  {startingCamera ? "Starting camera…" : "Start Camera Scanner"}
                </button>
              )}
            </div>
          </section>

          <form className="card grid content-start gap-4 p-5 sm:p-6" onSubmit={(event) => void verifyCode(event)}>
            <div>
              <h2 className="text-lg font-bold">Verify a handoff</h2>
              <p className="mt-1 text-sm text-[var(--muted)]">
                Choose the custody step, then scan or enter the QR token.
              </p>
            </div>

            <div className="grid grid-cols-2 gap-2" role="group" aria-label="Record type">
              <button
                type="button"
                className={`verify-mode ${recordType === "run" ? "is-active" : ""}`}
                aria-pressed={recordType === "run"}
                onClick={() => setRecordType("run")}
              >
                Dispatch run
              </button>
              <button
                type="button"
                className={`verify-mode ${recordType === "parcel" ? "is-active" : ""}`}
                aria-pressed={recordType === "parcel"}
                onClick={() => setRecordType("parcel")}
              >
                Parcel
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2" role="group" aria-label="Handoff type">
              <button
                type="button"
                className={`verify-mode ${mode === "pickup" ? "is-active" : ""}`}
                aria-pressed={mode === "pickup"}
                onClick={() => setMode("pickup")}
              >
                Verify pickup
              </button>
              <button
                type="button"
                className={`verify-mode ${mode === "delivery" ? "is-active" : ""}`}
                aria-pressed={mode === "delivery"}
                onClick={() => setMode("delivery")}
              >
                Verify delivery
              </button>
            </div>

            <label className="form-field">
              {recordType === "run"
                ? mode === "pickup" ? "Pickup OTP or run QR payload" : "Delivery PIN or run QR payload"
                : "QR token or parcel QR payload"}
              <textarea
                value={qrValue}
                onChange={(event) => setQrValue(event.target.value)}
                placeholder="Scan a code or enter the verification code"
                rows={3}
                required
              />
            </label>

            {(recordType === "parcel" && mode === "delivery" || recordType === "run") && (
              <label className="form-field">
                {recordType === "run" ? "Dispatch run ID" : "Parcel ID"}
                <input
                  value={recordId}
                  onChange={(event) => setRecordId(event.target.value)}
                  placeholder={recordType === "run" ? "Run ID from the dispatch board" : "Required if QR contains only a token"}
                />
              </label>
            )}

            <label className="form-field">
              {mode === "pickup" ? "Collected quantity" : "Received quantity"}
              <input
                type="number"
                min={0}
                step={1}
                value={actualQuantity}
                onChange={(event) => setActualQuantity(Number(event.target.value))}
                required
              />
            </label>

            {error && <p className="form-alert form-alert--error" role="alert">{error}</p>}
            {notice && (
              <p className="form-alert form-alert--success flex items-center gap-2" role="status">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                {notice}
              </p>
            )}

            <button type="submit" className="btn-primary w-full" disabled={verifying}>
              <QrCode className="h-4 w-4" aria-hidden="true" />
              {verifying ? "Verifying…" : "Verify code"}
            </button>
          </form>
        </div>
      </div>
    </AppShell>
  );
}
