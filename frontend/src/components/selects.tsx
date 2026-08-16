/** Reusable option loaders + selects for FK fields (enter once, link everywhere). */
import { useQuery } from "@tanstack/react-query";
import { Select, type SelectProps } from "@mantine/core";
import { api } from "../api/client";

interface Item {
  id: string;
  [k: string]: unknown;
}

export function useOptions(endpoint: string, labelKey = "name", extra = "") {
  return useQuery({
    queryKey: ["options", endpoint, extra],
    queryFn: async () => {
      const res = await api<{ items: Item[] }>(`${endpoint}?page_size=100${extra}`);
      return res.items.map((i) => ({
        value: i.id,
        label: String(i[labelKey] ?? i.id),
      }));
    },
    staleTime: 60_000,
  });
}

interface EntitySelectProps extends Omit<SelectProps, "data"> {
  endpoint: string;
  labelKey?: string;
  extra?: string;
}

export function EntitySelect({ endpoint, labelKey = "name", extra = "", ...rest }: EntitySelectProps) {
  const { data } = useOptions(endpoint, labelKey, extra);
  return <Select data={data ?? []} searchable clearable {...rest} />;
}

export const SiteSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/sites" {...p} />
);
export const LocationSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/locations" {...p} />
);
export const ActivitySelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/activities" {...p} />
);
export const ContractorSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/contractors" {...p} />
);
export const PersonSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/persons" labelKey="full_name" {...p} />
);
export const PermitTypeSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/permit-types" {...p} />
);
export const IncidentCategorySelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/incident-categories" {...p} />
);
export const HazardSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/hazards" {...p} />
);
export const CourseSelect = (p: Omit<EntitySelectProps, "endpoint">) => (
  <EntitySelect endpoint="/api/v1/hse/training-courses" labelKey="title" {...p} />
);
