import { useNavigate, useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Center, Group, Loader, Paper, Stack, Text, Title } from "@mantine/core";
import { api } from "../api/client";
import { StatusChip } from "../components/StatusChip";

const ROUTES: Record<string, (id: string) => string> = {
  person: (id) => `/persons/${id}`,
  employee: () => "/employees",
  contractor: (id) => `/contractors/${id}`,
  permit: (id) => `/permits/${id}`,
  incident: (id) => `/incidents/${id}`,
  risk: (id) => `/risks/${id}`,
  action: () => "/actions",
  inspection: (id) => `/inspections/${id}`,
  observation: () => "/observations",
  audit: (id) => `/audits/${id}`,
  jsa: () => "/jsas",
  training_course: () => "/training",
  compliance_requirement: () => "/compliance",
  document: () => "/documents",
  site: () => "/sites",
  location: () => "/sites",
  activity: () => "/activities",
};

export default function SearchResults() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const q = params.get("q") ?? "";

  const { data, isLoading } = useQuery({
    queryKey: ["search", q],
    queryFn: () => api<{ hits: any[] }>(`/api/v1/hse/search?q=${encodeURIComponent(q)}`),
    enabled: q.length >= 2,
  });

  if (isLoading)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  const groups = new Map<string, any[]>();
  (data?.hits ?? []).forEach((h) => {
    groups.set(h.entity_type, [...(groups.get(h.entity_type) ?? []), h]);
  });

  return (
    <Stack maw={760}>
      <Title order={3}>Search: “{q}”</Title>
      {groups.size === 0 && <Text c="dimmed">No results</Text>}
      {[...groups.entries()].map(([type, hits]) => (
        <Paper key={type} p="md">
          <Text fw={600} tt="capitalize" mb="xs">
            {type.replace(/_/g, " ")} ({hits.length})
          </Text>
          {hits.map((h) => (
            <Group
              key={h.id}
              py={6}
              style={{ cursor: "pointer", borderTop: "1px solid var(--mantine-color-gray-2)" }}
              onClick={() => {
                const route = ROUTES[type];
                if (route) navigate(route(h.id));
              }}
            >
              <Text size="sm" fw={600} w={110}>
                {h.ref}
              </Text>
              <Text size="sm" style={{ flex: 1 }} lineClamp={1}>
                {h.title}
              </Text>
              <StatusChip value={h.status} />
            </Group>
          ))}
        </Paper>
      ))}
    </Stack>
  );
}
