"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { ArrowRight, PackageCheck, RefreshCw } from "lucide-react";
import AppShell from "../components/AppShell";
import {
  DonationParcel,
  fetchDonationParcels,
  fetchMyOrganizations,
  fetchOrganizationDonations,
  OrganizationDonation,
  OrganizationSummary,
} from "../../lib/dispatch";

export default function Donor() {
  const [signedIn, setSignedIn] = useState(false);
  const [authChecked, setAuthChecked] = useState(false);
  const [loading, setLoading] = useState(true);
  const [organizations, setOrganizations] = useState<OrganizationSummary[]>([]);
  const [donations, setDonations] = useState<OrganizationDonation[]>([]);
  const [parcelsByDonation, setParcelsByDonation] = useState<
    Record<string, DonationParcel[]>
  >({});
  const [error, setError] = useState("");
  const [parcelWarning, setParcelWarning] = useState("");

  const loadDonations = useCallback(async () => {
    setLoading(true);
    setError("");
    setParcelWarning("");

    if (!localStorage.getItem("blanket-run-token")) {
      setSignedIn(false);
      setOrganizations([]);
      setDonations([]);
      setParcelsByDonation({});
      setLoading(false);
      setAuthChecked(true);
      return;
    }

    setSignedIn(true);
    try {
      const orgs = await fetchMyOrganizations();
      setOrganizations(orgs);
      if (orgs.length === 0) {
        setDonations([]);
        setParcelsByDonation({});
        return;
      }

      const donationsByOrg = await Promise.all(
        orgs.map((org) => fetchOrganizationDonations(org.organization_id))
      );
      const loadedDonations = donationsByOrg.flat();
      setDonations(loadedDonations);

      const parcelResults = await Promise.allSettled(
        loadedDonations.map(async (donation) => ({
          donationId: donation.donation_id,
          parcels: await fetchDonationParcels(donation.donation_id),
        }))
      );
      const nextParcels: Record<string, DonationParcel[]> = {};
      let failedParcelReads = 0;
      for (const result of parcelResults) {
        if (result.status === "fulfilled") {
          nextParcels[result.value.donationId] = result.value.parcels;
        } else {
          failedParcelReads += 1;
        }
      }
      setParcelsByDonation(nextParcels);
      if (failedParcelReads > 0) {
        setParcelWarning(
          `Parcel details could not be loaded for ${failedParcelReads} donation${failedParcelReads === 1 ? "" : "s"}.`
        );
      }
    } catch (loadError) {
      setError(
        loadError instanceof Error
          ? loadError.message
          : "Donations could not be loaded. Please try again."
      );
      setDonations([]);
      setParcelsByDonation({});
    } finally {
      setLoading(false);
      setAuthChecked(true);
    }
  }, []);

  useEffect(() => {
    // This effect starts the initial donation and parcel data request.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void loadDonations();
  }, [loadDonations]);

  return (
    <AppShell>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Organization inventory</p>
          <h1 className="mt-1 text-3xl font-extrabold">My donations</h1>
          <p className="mt-2 text-sm text-[var(--muted)]">
            Track available stock, parcels, and volunteer custody.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void loadDonations()}
            disabled={loading}
            className="btn-secondary"
          >
            <RefreshCw className="h-4 w-4" aria-hidden="true" />
            Refresh
          </button>
          <Link href="/donor/new" className="btn-primary whitespace-nowrap">
            New donation <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {!authChecked || loading ? (
        <div className="mt-8 grid gap-4" aria-label="Loading donations" role="status">
          {[0, 1, 2].map((item) => (
            <div key={item} className="card h-32 animate-pulse bg-[var(--surface)] p-5">
              <span className="block h-4 w-1/3 rounded bg-[var(--surface-raised)]" />
              <span className="mt-4 block h-3 w-2/3 rounded bg-[var(--surface-raised)]" />
            </div>
          ))}
        </div>
      ) : !signedIn ? (
        <section className="card mx-auto mt-8 max-w-2xl p-6 sm:p-8">
          <PackageCheck className="h-8 w-8 text-[var(--lime)]" aria-hidden="true" />
          <h2 className="mt-4 text-xl font-bold">Sign in to view organization donations</h2>
          <p className="mt-2 text-sm text-[var(--muted)]">
            Donation inventory is visible to authorized organization members.
          </p>
          <Link href="/login" className="btn-primary mt-5">
            Sign in <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </section>
      ) : error ? (
        <div className="mt-6 rounded-xl border border-[var(--critical-border)] bg-[var(--critical-fill)] p-4 text-[var(--pink)]" role="alert">
          {error}
        </div>
      ) : organizations.length === 0 ? (
        <section className="card mt-8 p-6">
          <h2 className="text-lg font-bold">No organization access yet</h2>
          <p className="mt-2 text-sm text-[var(--muted)]">
            An organization manager can add you before you register or manage donations.
          </p>
          <Link href="/register" className="btn-secondary mt-4">
            Create a volunteer account
          </Link>
        </section>
      ) : (
        <>
          {parcelWarning && (
            <p className="mt-5 rounded-xl border border-[var(--high-border)] bg-[var(--high-fill)] p-3 text-sm text-[var(--yellow)]" role="status">
              {parcelWarning}
            </p>
          )}
          {donations.length === 0 ? (
            <section className="card mt-8 p-6">
              <h2 className="text-lg font-bold">No donations registered</h2>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Add your organization’s available winter relief stock to the dispatch pool.
              </p>
              <Link href="/donor/new" className="btn-primary mt-4">
                Register a donation <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </section>
          ) : (
            <div className="mt-7 grid gap-4 lg:grid-cols-2">
              {donations.map((donation) => {
                const organization = organizations.find(
                  (item) => item.organization_id === donation.organization_id
                );
                const parcels = parcelsByDonation[donation.donation_id] ?? [];
                return (
                  <article key={donation.donation_id} className="card p-5 sm:p-6">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-xs font-bold uppercase tracking-wide text-[var(--lime)]">
                          {organization?.name ?? "Organization"}
                        </p>
                        <h2 className="mt-2 text-lg font-bold">{donation.title}</h2>
                        <p className="mt-1 text-sm text-[var(--muted)]">
                          {donation.pickup_city}, {donation.pickup_state} · {donation.category}
                        </p>
                      </div>
                      <span className="status-badge status-badge--normal">
                        {donation.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    <div className="donation-inventory-grid mt-5">
                      <span><strong>{donation.available_quantity}</strong> available</span>
                      <span><strong>{donation.reserved_quantity}</strong> reserved</span>
                      <span><strong>v{donation.version}</strong> inventory</span>
                    </div>
                    <div className="mt-5 border-t border-[var(--line)] pt-4">
                      <p className="text-sm font-bold">Parcels ({parcels.length})</p>
                      {parcels.length === 0 ? (
                        <p className="mt-2 text-sm text-[var(--muted)]">No parcels registered.</p>
                      ) : (
                        <ul className="mt-3 space-y-2">
                          {parcels.map((parcel) => (
                            <li
                              key={parcel.parcel_id}
                              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--line)] bg-[var(--surface-raised)] px-3 py-2 text-sm"
                            >
                              <span>{parcel.item_type} · {parcel.committed_quantity} units</span>
                              <span className="text-[var(--muted)]">{parcel.status.replaceAll("_", " ")}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </AppShell>
  );
}
