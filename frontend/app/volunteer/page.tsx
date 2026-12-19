"use client";

import { useState } from "react";
import AppShell from "../components/AppShell";
import { apiFetch } from "../../lib/api";

interface PickupOffer {
  offer_id: string;
  distance_meters?: number | null;
}

export default function Volunteer() {
  const [offers, setOffers] = useState<PickupOffer[]>([]);
  const [message, setMessage] = useState("");
  const [isLocating, setIsLocating] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  function findNearbyRequests() {
    setMessage("");
    if (!navigator.geolocation) {
      setMessage("This browser does not support device location.");
      return;
    }

    setIsLocating(true);
    navigator.geolocation.getCurrentPosition(
      async (position) => {
        const query = new URLSearchParams({
          latitude: String(position.coords.latitude),
          longitude: String(position.coords.longitude),
          radius_meters: "5000",
        });
        try {
          const response = await apiFetch(
            `/v1/parcels/offers/nearby?${query.toString()}`
          );
          const body = (await response.json()) as {
            data?: PickupOffer[];
            error?: { message?: string };
          };
          if (!response.ok) {
            throw new Error(body.error?.message ?? "Nearby requests could not be loaded.");
          }
          setOffers(body.data ?? []);
          setHasSearched(true);
          setMessage(
            "Location was used once to find nearby requests and was not added to your profile."
          );
        } catch (error) {
          setOffers([]);
          setMessage(
            error instanceof Error
              ? error.message
              : "Nearby requests could not be loaded."
          );
        } finally {
          setIsLocating(false);
        }
      },
      (error) => {
        setMessage(
          error.code === error.PERMISSION_DENIED
            ? "Location permission was denied. Allow it in your browser settings to find nearby requests."
            : error.code === error.POSITION_UNAVAILABLE
              ? "Your device location is currently unavailable."
              : "Finding your location timed out. Please try again."
        );
        setIsLocating(false);
      },
      { enableHighAccuracy: false, timeout: 10000, maximumAge: 60000 }
    );
  }

  async function openOffer(offerId: string) {
    setMessage("");
    const response = await apiFetch(`/v1/parcels/offers/${offerId}/open`, { method: "POST" });
    if (!response.ok) {
      setMessage((await response.json()).error?.message ?? "Offer could not be opened.");
      return;
    }
    setMessage("Offer reserved for you. Confirm when ready.");
  }

  async function confirmOffer(offerId: string) {
    const response = await apiFetch(`/v1/parcels/offers/${offerId}/confirm`, { method: "POST" });
    setMessage(response.ok ? "Pickup request confirmed." : ((await response.json()).error?.message ?? "Confirmation failed."));
  }
  return (
    <AppShell>
      <h1 className="text-3xl font-extrabold">Nearby pickup requests</h1>
      <p className="mt-2 max-w-2xl text-slate-600">
        Your device location is requested only when you choose to search. It is
        sent once to find nearby offers and is not saved to your profile.
      </p>
      <button
        className="btn-primary mt-5"
        onClick={findNearbyRequests}
        disabled={isLocating}
      >
        {isLocating ? "Finding nearby requests..." : "Find nearby requests"}
      </button>
      {message && (
        <p className="mt-4 rounded-xl bg-blue-50 p-3 text-sm" role="status">
          {message}
        </p>
      )}
      <div className="mt-8 grid gap-4">
        {offers.length === 0 && (
          <div className="card p-6">
            <p className="font-bold">
              {hasSearched
                ? "No nearby requests are available"
                : "Search for nearby requests"}
            </p>
            <p className="mt-2 text-sm text-slate-600">
              {hasSearched
                ? "There are no pickup requests within 5 km right now."
                : "Choose the button above to use your location for a one-time search."}
            </p>
          </div>
        )}
        {offers.map((offer) => (
          <div className="card p-6" key={offer.offer_id}>
            <p className="font-bold">Donation pickup request</p>
            <p className="mt-1 text-sm text-slate-600">{offer.distance_meters ?? "?"} m away</p>
            <div className="mt-4 flex gap-3">
              <button className="btn-primary" onClick={() => openOffer(offer.offer_id)}>Open request</button>
              <button className="btn-secondary" onClick={() => confirmOffer(offer.offer_id)}>Confirm pickup</button>
            </div>
          </div>
        ))}
      </div>
    </AppShell>
  );
}
