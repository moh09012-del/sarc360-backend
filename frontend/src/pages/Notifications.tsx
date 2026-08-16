import { useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Button, Center, Group, Indicator, Loader, Paper, Stack, Text, Title } from "@mantine/core";
import { api } from "../api/client";

const ROUTES: Record<string, (id: string) => string> = {
  permit: (id) => `/permits/${id}`,
  incident: (id) => `/incidents/${id}`,
  risk: (id) => `/risks/${id}`,
  hse_action: () => "/actions/my",
  action: () => "/actions/my",
  training_record: () => "/training",
  person_competency: () => "/training",
  document: () => "/documents",
  compliance_requirement: () => "/compliance",
  contractor: () => "/contractors",
};

export default function NotificationsPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const { data, isLoading } = useQuery({
    queryKey: ["notifications"],
    queryFn: () => api<any[]>("/api/v1/hse/notifications"),
  });
  const invalidate = () => {
    qc.invalidateQueries({ queryKey: ["notifications"] });
    qc.invalidateQueries({ queryKey: ["unread-count"] });
  };
  const markRead = useMutation({
    mutationFn: (id: string) => api(`/api/v1/hse/notifications/${id}/read`, { method: "POST" }),
    onSuccess: invalidate,
  });
  const markAll = useMutation({
    mutationFn: () => api("/api/v1/hse/notifications/read-all", { method: "POST" }),
    onSuccess: invalidate,
  });

  if (isLoading)
    return (
      <Center py="xl">
        <Loader />
      </Center>
    );

  return (
    <Stack maw={720}>
      <Group justify="space-between">
        <Title order={3}>Notifications</Title>
        <Button size="xs" variant="light" onClick={() => markAll.mutate()}>
          Mark all read
        </Button>
      </Group>
      {!data?.length ? (
        <Text c="dimmed">No notifications</Text>
      ) : (
        data.map((n) => (
          <Paper
            key={n.id}
            p="sm"
            style={{ cursor: "pointer", opacity: n.is_read ? 0.65 : 1 }}
            onClick={() => {
              if (!n.is_read) markRead.mutate(n.id);
              const route = n.entity_type && ROUTES[n.entity_type];
              if (route && n.entity_id) navigate(route(n.entity_id));
            }}
          >
            <Group wrap="nowrap" gap="sm">
              <Indicator color="red" disabled={n.is_read} size={8} mt={6} />
              <div style={{ flex: 1 }}>
                <Text size="sm" fw={n.is_read ? 400 : 600}>
                  {n.title}
                </Text>
                {n.message && (
                  <Text size="xs" c="dimmed">
                    {n.message}
                  </Text>
                )}
                <Text size="xs" c="dimmed">
                  {new Date(n.created_at).toLocaleString()}
                </Text>
              </div>
            </Group>
          </Paper>
        ))
      )}
    </Stack>
  );
}
