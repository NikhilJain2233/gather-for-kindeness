import { apiFetch } from "./api";

export type WinterItemCategory =
  | "HEAVY_BLANKETS"
  | "THERMAL_JACKETS"
  | "KIDS_WOOLENS"
  | "SHAWLS_GLOVES"
  | "CLOTHING";

export type VehicleType = "SCOOTER" | "AUTO" | "HATCHBACK" | "VAN";

export const VEHICLE_CAPACITY_MAP: Record<VehicleType, number> = {
  SCOOTER: 5,
  AUTO: 12,
  HATCHBACK: 20,
  VAN: 40,
};

export type ColdWaveSeverity = "CRITICAL" | "HIGH" | "NORMAL";

export type DispatchRunStatus =
  | "CLAIMED"
  | "IN_TRANSIT"
  | "REROUTE_NEEDED"
  | "DELIVERED"
  | "CANCELLED";

export interface ShelterNeed {
  need_id: string;
  organization_id: string;
  shelter_name: string;
  city: string;
  state: string | null;
  item_category: string;
  needed_quantity: number;
  in_transit_quantity: number;
  fulfilled_quantity: number;
  remaining_unclaimed_need: number;
  min_temp_c: number;
  severity: ColdWaveSeverity | string;
  lat: number | null;
  lng: number | null;
  contact_hint: string | null;
  version: number;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface DispatchRun {
  run_id: string;
  donation_id: string;
  donation_org_id: string;
  shelter_need_id: string;
  shelter_org_id: string;
  shelter_name: string;
  volunteer_id: string;
  vehicle_type: VehicleType | string;
  claimed_quantity: number;
  collected_quantity: number | null;
  delivered_quantity: number | null;
  surplus_quantity: number;
  suggested_reroute_need_id: string | null;
  rerouted_from_need_id: string | null;
  status: DispatchRunStatus | string;
  proof_object_keys: string[];
  discrepancy_reason: string | null;
  cancel_reason: string | null;
  distance_km: number | null;
  version: number;
  created_at: string;
  updated_at: string;
  delivered_at: string | null;
}

export type DispatchTrackingMember = Pick<
  DispatchRun,
  | "run_id"
  | "shelter_name"
  | "status"
  | "vehicle_type"
  | "claimed_quantity"
  | "surplus_quantity"
  | "suggested_reroute_need_id"
  | "rerouted_from_need_id"
  | "distance_km"
  | "version"
  | "created_at"
  | "updated_at"
> & {
  location_latitude: number | null;
  location_longitude: number | null;
  location_updated_at: string | null;
};

export interface DispatchRoutePoint {
  label: string;
  city: string;
  lat: number | null;
  lng: number | null;
}

export interface DispatchRoute {
  run_id: string;
  pickup: DispatchRoutePoint;
  destination: DispatchRoutePoint;
  suggested_destination: DispatchRoutePoint | null;
  previous_destination: DispatchRoutePoint | null;
}

export interface DispatchClaimResponse {
  run: DispatchRun;
  pickup_otp: string;
  delivery_pin: string;
}

export interface ShelterNeedAdjustmentResponse {
  need: ShelterNeed;
  surplus_detected: number;
  flagged_runs: DispatchRun[];
}

export interface RunRerouteResponse {
  primary_run: DispatchRun;
  split_run: DispatchRun | null;
  rerouted_quantity: number;
  target_shelter_need: ShelterNeed;
}

export interface DispatchMatch {
  donation_id: string;
  donation_title: string;
  available_quantity: number;
  donation_version: number;
  shelter_need_id: string;
  shelter_name: string;
  remaining_unclaimed_need: number;
  need_version: number;
  city: string;
  distance_km: number | null;
  recommended_quantity: number;
  cold_wave_severity: ColdWaveSeverity | string;
  min_temp_c: number;
  match_score: number;
  reason_tags: string[];
}

export interface WeatherSyncResponse {
  updated_count: number;
  critical_need_ids: string[];
  source: string;
  needs: ShelterNeed[];
}

export interface PresignProofResponse {
  upload_url: string;
  object_key: string;
  bucket: string;
  expires_in_seconds: number;
  required_headers: Record<string, string>;
}

export interface DispatchEvent {
  event_id: string;
  run_id: string;
  event_type: string;
  actor_id: string;
  detail: string;
  created_at: string;
}

export interface OrganizationSummary {
  organization_id: string;
  name: string;
  city?: string | null;
  organization_type?: string;
}

export type DonationCategory =
  | "FOOD"
  | "CLOTHING"
  | "BOOKS"
  | "MEDICINE"
  | "HYGIENE"
  | "HOUSEHOLD"
  | "OTHER";

export type ParcelItemType = "BLANKET" | "JACKET";

export interface OrganizationDonation {
  donation_id: string;
  organization_id: string;
  title: string;
  description: string | null;
  category: DonationCategory;
  quantity: number;
  item_type: string | null;
  committed_quantity: number | null;
  collected_quantity: number;
  remaining_quantity: number | null;
  unit: string;
  available_quantity: number;
  reserved_quantity: number;
  status: string;
  version: number;
  pickup_city: string;
  pickup_state: string;
  pickup_instructions: string | null;
  created_at: string;
  updated_at: string;
}

export interface DonationParcel {
  parcel_id: string;
  donation_id: string;
  item_type: ParcelItemType;
  committed_quantity: number;
  status: string;
}

export interface CreatedDonationParcel extends DonationParcel {
  qr_token: string;
}

export interface CreateDonationPayload {
  title: string;
  description?: string;
  category: DonationCategory;
  quantity: number;
  item_type?: string;
  committed_quantity?: number;
  unit: string;
  pickup_city: string;
  pickup_state: string;
  pickup_instructions?: string;
}

interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  error?: { code?: string; message?: string } | null;
}

export async function apiJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await apiFetch(path, init);
  let body: ApiEnvelope<T> | null = null;
  try {
    body = (await response.json()) as ApiEnvelope<T>;
  } catch {
    body = null;
  }
  if (!response.ok || !body?.success) {
    const message =
      body?.error?.message ?? `Request failed (${response.status} ${response.statusText})`;
    throw new Error(message);
  }
  return body.data;
}

export interface PublicDonation {
  donation_id: string;
  organization_id: string;
  title: string;
  category: string;
  available_quantity: number;
  unit: string;
  pickup_city: string;
  pickup_state: string;
  lat: number | null;
  lng: number | null;
  warmth_rating: number | null;
  status: string;
}

export function fetchPublicDonation(donationId: string) {
  return apiJson<PublicDonation>(
    `/v1/donations/${encodeURIComponent(donationId)}`
  );
}

export function fetchDispatchMatches(params?: {
  city?: string;
  vehicleType?: VehicleType;
  limit?: number;
}) {
  const q = new URLSearchParams();
  if (params?.city) q.set("city", params.city);
  if (params?.vehicleType) q.set("vehicle_type", params.vehicleType);
  if (params?.limit) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiJson<DispatchMatch[]>(`/v1/dispatch/matches${qs ? `?${qs}` : ""}`);
}

export function fetchShelterNeeds(params?: {
  status?: string;
  city?: string;
  limit?: number;
}) {
  const q = new URLSearchParams();
  if (params?.status) q.set("status", params.status);
  if (params?.city) q.set("city", params.city);
  if (params?.limit) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiJson<ShelterNeed[]>(`/v1/dispatch/needs${qs ? `?${qs}` : ""}`);
}

export function fetchMyRuns() {
  return apiJson<DispatchRun[]>("/v1/dispatch/runs/me");
}

export function fetchDispatchRoute(runId: string) {
  return apiJson<DispatchRoute>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/route`
  );
}

export function fetchDispatchTrackingGroup(runId: string) {
  return apiJson<DispatchTrackingMember[]>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/tracking`
  );
}

export function shareDispatchLocation(
  runId: string,
  location: { latitude: number; longitude: number }
) {
  return apiJson<DispatchRun>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/location`,
    { method: "PUT", body: JSON.stringify(location) }
  );
}

export function stopSharingDispatchLocation(runId: string) {
  return apiJson<{ location_removed: boolean }>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/location`,
    { method: "DELETE" }
  );
}

export function fetchDispatchEvents(limit = 25) {
  return apiJson<DispatchEvent[]>(`/v1/dispatch/events?limit=${limit}`);
}

interface UserOrganizationMembership {
  organization_id: string;
  membership_role: string;
  membership_status: string;
}

export async function fetchMyOrganizations(): Promise<OrganizationSummary[]> {
  const memberships = await apiJson<UserOrganizationMembership[]>(
    "/v1/users/me/organizations"
  );
  const activeMemberships = memberships.filter(
    (membership) => membership.membership_status === "ACTIVE"
  );
  if (activeMemberships.length === 0) return [];

  const catalog = await apiJson<OrganizationSummary[]>(
    "/v1/organizations?limit=100"
  ).catch(() => [] as OrganizationSummary[]);
  const byId = new Map(catalog.map((org) => [org.organization_id, org]));

  const resolved = await Promise.all(
    activeMemberships.map(async (membership): Promise<OrganizationSummary> => {
      const existing = byId.get(membership.organization_id);
      if (existing) return existing;
      try {
        return await apiJson<OrganizationSummary>(
          `/v1/organizations/${encodeURIComponent(membership.organization_id)}`
        );
      } catch {
        return {
          organization_id: membership.organization_id,
          name: membership.organization_id,
        };
      }
    })
  );
  return resolved;
}

export function fetchOrganizationDonations(organizationId: string) {
  return apiJson<OrganizationDonation[]>(
    `/v1/organizations/${encodeURIComponent(organizationId)}/donations?limit=50`
  );
}

export function fetchDonationParcels(donationId: string) {
  return apiJson<DonationParcel[]>(
    `/v1/parcels/donations/${encodeURIComponent(donationId)}`
  );
}

export function createOrganizationDonation(
  organizationId: string,
  payload: CreateDonationPayload
) {
  return apiJson<OrganizationDonation>(
    `/v1/organizations/${encodeURIComponent(organizationId)}/donations`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function createDonationParcel(
  donationId: string,
  payload: {
    committed_quantity: number;
    item_type: ParcelItemType;
    size?: string;
  }
) {
  return apiJson<CreatedDonationParcel>(
    `/v1/parcels/donations/${encodeURIComponent(donationId)}`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function fetchOrgNeeds(organizationId: string) {
  return apiJson<ShelterNeed[]>(
    `/v1/dispatch/organizations/${encodeURIComponent(organizationId)}/needs`
  );
}

export function fetchOrgIncomingRuns(organizationId: string) {
  return apiJson<DispatchRun[]>(
    `/v1/dispatch/organizations/${encodeURIComponent(organizationId)}/incoming-runs`
  );
}

export function createShelterNeed(
  organizationId: string,
  payload: {
    title: string;
    item_category: WinterItemCategory;
    needed_quantity: number;
    min_temp_c: number;
    lat?: number;
    lng?: number;
    contact_hint?: string;
  }
) {
  return apiJson<ShelterNeed>(
    `/v1/dispatch/organizations/${encodeURIComponent(organizationId)}/needs`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function adjustShelterNeed(
  organizationId: string,
  needId: string,
  payload: {
    needed_quantity: number;
    expected_version?: number;
    min_temp_c?: number;
    reason?: string;
  }
) {
  return apiJson<ShelterNeedAdjustmentResponse>(
    `/v1/dispatch/organizations/${encodeURIComponent(organizationId)}/needs/${encodeURIComponent(needId)}`,
    { method: "PATCH", body: JSON.stringify(payload) }
  );
}

export function claimPoolRun(payload: {
  donation_id: string;
  shelter_need_id: string;
  quantity: number;
  vehicle_type: VehicleType;
  expected_donation_version?: number;
  expected_need_version?: number;
}) {
  return apiJson<DispatchClaimResponse>("/v1/dispatch/claims", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function verifyRunPickup(
  runId: string,
  payload: { otp: string; actual_quantity?: number; discrepancy_reason?: string }
) {
  return apiJson<DispatchRun>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/verify-pickup`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function rerouteRun(
  runId: string,
  payload: { target_shelter_need_id?: string; split_quantity?: number }
) {
  return apiJson<RunRerouteResponse>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/reroute`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function verifyRunDelivery(
  runId: string,
  payload: {
    pin: string;
    actual_received_quantity: number;
    proof_object_keys?: string[];
    inspection_notes?: string;
    discrepancy_reason?: string;
  }
) {
  return apiJson<DispatchRun>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/verify-delivery`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function cancelRun(runId: string, reason: string) {
  return apiJson<DispatchRun>(
    `/v1/dispatch/runs/${encodeURIComponent(runId)}/cancel`,
    { method: "POST", body: JSON.stringify({ reason }) }
  );
}

export function presignProofUpload(payload: {
  run_id: string;
  content_type: "image/jpeg" | "image/png" | "image/webp";
  filename: string;
}) {
  return apiJson<PresignProofResponse>("/v1/dispatch/proofs/presign", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function syncWeatherPriority(payload: {
  simulate_cold_wave?: boolean;
  simulated_temp_c?: number;
  city?: string;
}) {
  return apiJson<WeatherSyncResponse>("/v1/dispatch/weather/sync", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
