"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2 } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import AppShell from "../../components/AppShell";
import {
  createDonationParcel,
  createOrganizationDonation,
  DonationCategory,
  CreatedDonationParcel,
  fetchMyOrganizations,
  OrganizationDonation,
  OrganizationSummary,
  ParcelItemType,
} from "../../../lib/dispatch";

export default function NewDonation() {
  const [authChecked, setAuthChecked] = useState(false);
  const [signedIn, setSignedIn] = useState(false);
  const [organizations, setOrganizations] = useState<OrganizationSummary[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [loadingOrganizations, setLoadingOrganizations] = useState(true);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState<DonationCategory>("CLOTHING");
  const [itemType, setItemType] = useState<ParcelItemType>("BLANKET");
  const [quantity, setQuantity] = useState(1);
  const [unit, setUnit] = useState("items");
  const [city, setCity] = useState("");
  const [state, setState] = useState("");
  const [pickupInstructions, setPickupInstructions] = useState("");
  const [createParcel, setCreateParcel] = useState(false);
  const [parcelSize, setParcelSize] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [createdDonation, setCreatedDonation] = useState<OrganizationDonation | null>(null);
  const [createdParcel, setCreatedParcel] = useState<CreatedDonationParcel | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("blanket-run-token");
    // Resolve the client-only token before loading organization data.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setSignedIn(Boolean(token));
    setAuthChecked(true);
    if (!token) {
      setLoadingOrganizations(false);
      return;
    }

    let cancelled = false;
    void fetchMyOrganizations()
      .then((items) => {
        if (cancelled) return;
        setOrganizations(items);
        setOrganizationId(items[0]?.organization_id ?? "");
      })
      .catch((loadError: unknown) => {
        if (!cancelled) {
          setError(
            loadError instanceof Error
              ? loadError.message
              : "Organizations could not be loaded."
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoadingOrganizations(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    setCreatedDonation(null);
    setCreatedParcel(null);

    if (!organizationId) {
      setError("Choose an organization with donation manager access.");
      return;
    }
    if (title.trim().length < 2) {
      setError("Enter a donation name with at least two characters.");
      return;
    }
    if (!Number.isInteger(quantity) || quantity < 1) {
      setError("Quantity must be a whole number greater than zero.");
      return;
    }
    if (city.trim().length < 2 || state.trim().length < 2) {
      setError("Enter the pickup city and state.");
      return;
    }

    setSubmitting(true);
    try {
      const donation = await createOrganizationDonation(organizationId, {
        title: title.trim(),
        description: description.trim() || undefined,
        category,
        item_type: itemType,
        quantity,
        committed_quantity: createParcel ? quantity : undefined,
        unit: unit.trim() || "items",
        pickup_city: city.trim(),
        pickup_state: state.trim(),
        pickup_instructions: pickupInstructions.trim() || undefined,
      });
      setCreatedDonation(donation);

      if (createParcel) {
        try {
          const parcel = await createDonationParcel(donation.donation_id, {
            committed_quantity: quantity,
            item_type: itemType,
            size: parcelSize.trim() || undefined,
          });
          setCreatedParcel(parcel);
          setNotice(`Donation and parcel registered for ${donation.title}.`);
        } catch (parcelError) {
          setError(
            `Donation ${donation.donation_id} was created, but parcel creation failed: ${
              parcelError instanceof Error ? parcelError.message : "Unknown service error."
            }`
          );
        }
      } else {
        setNotice(`Donation registered for ${donation.title}.`);
      }
    } catch (submitError) {
      setError(
        submitError instanceof Error
          ? submitError.message
          : "The donation could not be registered. Please try again."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell>
      <div className="mb-5">
        <Link href="/donor" className="inline-flex items-center gap-2 text-sm font-bold text-[var(--lime)]">
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          My donations
        </Link>
        <p className="eyebrow mt-5">Organization inventory</p>
        <h1 className="mt-1 text-3xl font-extrabold">Register donation</h1>
      </div>

      {!authChecked || loadingOrganizations ? (
        <div className="card h-48 max-w-3xl animate-pulse p-6" role="status">
          Loading organization access…
        </div>
      ) : !signedIn ? (
        <section className="card max-w-2xl p-6">
          <h2 className="text-xl font-bold">Sign in to register a donation</h2>
          <p className="mt-2 text-sm text-[var(--muted)]">
            Only authorized organization members can add donation inventory.
          </p>
          <Link href="/login" className="btn-primary mt-5">
            Sign in <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </section>
      ) : organizations.length === 0 ? (
        <section className="card max-w-2xl p-6">
          <h2 className="text-xl font-bold">No organization access yet</h2>
          <p className="mt-2 text-sm text-[var(--muted)]">
            Ask an organization manager to add you before registering inventory.
          </p>
          {error && <p className="mt-4 text-sm text-[var(--pink)]" role="alert">{error}</p>}
        </section>
      ) : (
        <div className="grid max-w-5xl gap-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(260px,0.8fr)]">
          <form className="card grid gap-5 p-5 sm:p-7" onSubmit={(event) => void submit(event)}>
            <label className="form-field">
              Organization
              <select
                value={organizationId}
                onChange={(event) => setOrganizationId(event.target.value)}
                required
              >
                {organizations.map((organization) => (
                  <option key={organization.organization_id} value={organization.organization_id}>
                    {organization.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="form-field">
              Donation name
              <input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="Winter blankets for neighborhood shelters"
                minLength={2}
                maxLength={120}
                required
              />
            </label>

            <label className="form-field">
              Description
              <textarea
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Describe the items and any relevant condition details."
                maxLength={1000}
                rows={3}
              />
            </label>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="form-field">
                Category
                <select
                  value={category}
                  onChange={(event) => setCategory(event.target.value as DonationCategory)}
                >
                  <option value="FOOD">Food</option>
                  <option value="CLOTHING">Clothing</option>
                  <option value="BOOKS">Books</option>
                  <option value="MEDICINE">Medicine</option>
                  <option value="HYGIENE">Hygiene</option>
                  <option value="HOUSEHOLD">Household</option>
                  <option value="OTHER">Other</option>
                </select>
              </label>
              <label className="form-field">
                Quantity
                <input
                  type="number"
                  min={1}
                  max={100000}
                  step={1}
                  value={quantity}
                  onChange={(event) => setQuantity(Number(event.target.value))}
                  required
                />
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="form-field">
                Unit
                <input
                  value={unit}
                  onChange={(event) => setUnit(event.target.value)}
                  placeholder="items"
                  maxLength={40}
                  required
                />
              </label>
              <label className="form-field">
                Item type
                <select
                  value={itemType}
                  onChange={(event) => setItemType(event.target.value as ParcelItemType)}
                >
                  <option value="BLANKET">Blanket</option>
                  <option value="JACKET">Jacket</option>
                </select>
              </label>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="form-field">
                Pickup city
                <input
                  value={city}
                  onChange={(event) => setCity(event.target.value)}
                  placeholder="Delhi"
                  minLength={2}
                  maxLength={100}
                  required
                />
              </label>
              <label className="form-field">
                Pickup state
                <input
                  value={state}
                  onChange={(event) => setState(event.target.value)}
                  placeholder="Delhi"
                  minLength={2}
                  maxLength={100}
                  required
                />
              </label>
            </div>

            <label className="form-field">
              Collection instructions
              <textarea
                value={pickupInstructions}
                onChange={(event) => setPickupInstructions(event.target.value)}
                placeholder="Add a pickup window or contact guidance."
                maxLength={1000}
                rows={2}
              />
            </label>

            <label className="donation-parcel-toggle">
              <input
                type="checkbox"
                checked={createParcel}
                onChange={(event) => setCreateParcel(event.target.checked)}
              />
              <span>
                <strong>Create a trackable parcel</strong>
                <span>Register a parcel and issue a scannable handoff code.</span>
              </span>
            </label>
            {createParcel && (
              <label className="form-field">
                Parcel size or variant (optional)
                <input
                  value={parcelSize}
                  onChange={(event) => setParcelSize(event.target.value)}
                  placeholder="Adult / standard"
                  maxLength={40}
                />
              </label>
            )}

            {error && (
              <p className="form-alert form-alert--error" role="alert">{error}</p>
            )}
            {notice && (
              <p className="form-alert form-alert--success" role="status">{notice}</p>
            )}

            <button type="submit" className="btn-primary w-full sm:w-fit" disabled={submitting}>
              {submitting ? "Registering…" : "Register donation"}
              {!submitting && <ArrowRight className="h-4 w-4" aria-hidden="true" />}
            </button>
          </form>

          <aside className="space-y-4">
            <div className="card p-5">
              <h2 className="text-base font-bold">What happens next?</h2>
              <p className="mt-2 text-sm leading-6 text-[var(--muted)]">
                Your donation becomes visible to dispatch matching once it is accepted by the service.
                Track stock and custody from My donations.
              </p>
            </div>
            {createdDonation && (
              <div className="card p-5" role="status">
                <CheckCircle2 className="h-6 w-6 text-[var(--lime)]" aria-hidden="true" />
                <h2 className="mt-3 font-bold">{createdDonation.title}</h2>
                <p className="mt-1 break-all text-xs text-[var(--muted)]">
                  Donation ID: {createdDonation.donation_id}
                </p>
                {createdParcel && (
                  <div className="mt-5 rounded-2xl border border-[var(--line)] bg-[var(--surface-raised)] p-4 text-center">
                    <p className="text-sm font-bold">Parcel handoff QR</p>
                    <QRCodeSVG
                      className="mx-auto mt-3 h-40 w-40"
                      value={JSON.stringify({
                        parcel_id: createdParcel.parcel_id,
                        qr_token: createdParcel.qr_token,
                      })}
                      bgColor="#f5f0e1"
                      fgColor="#0a0a0a"
                      level="Q"
                    />
                    <p className="mt-3 break-all font-mono text-xs text-[var(--muted)]">
                      Parcel {createdParcel.parcel_id}
                    </p>
                  </div>
                )}
              </div>
            )}
          </aside>
        </div>
      )}
    </AppShell>
  );
}
