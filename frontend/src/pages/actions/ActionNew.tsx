import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Button, Group, Paper, Select, Stack, Textarea, TextInput, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { PersonSelect, SiteSelect } from "../../components/selects";

export default function ActionNew() {
  const navigate = useNavigate();
  const [f, setF] = useState<Record<string, string | null>>({
    title: "", description: "", due_date: "", priority: "medium",
    action_type: "corrective", source_type: "other", owner_person_id: null, site_id: null,
  });
  const set = (k: string, v: string | null) => setF((x) => ({ ...x, [k]: v }));

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/actions", {
        method: "POST",
        json: Object.fromEntries(Object.entries(f).filter(([, v]) => v)),
      }),
    onSuccess: () => {
      notifications.show({ message: "Action created", color: "teal" });
      navigate("/actions");
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <Stack maw={560}>
      <Title order={3}>New Action</Title>
      <Paper p="md">
        <Stack gap="sm">
          <TextInput label="Title" required value={f.title ?? ""} onChange={(e) => set("title", e.currentTarget.value)} />
          <Textarea label="Description" value={f.description ?? ""} onChange={(e) => set("description", e.currentTarget.value)} />
          <Group grow>
            <TextInput label="Due date" type="date" required value={f.due_date ?? ""} onChange={(e) => set("due_date", e.currentTarget.value)} />
            <Select label="Priority" data={["low", "medium", "high", "critical"]} value={f.priority} onChange={(v) => set("priority", v)} />
          </Group>
          <Group grow>
            <Select label="Type" data={["corrective", "preventive", "improvement"]} value={f.action_type} onChange={(v) => set("action_type", v)} />
            <SiteSelect label="Site" value={f.site_id} onChange={(v) => set("site_id", v)} />
          </Group>
          <PersonSelect label="Responsible person" value={f.owner_person_id} onChange={(v) => set("owner_person_id", v)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => navigate("/actions")}>Cancel</Button>
            <Button onClick={() => create.mutate()} loading={create.isPending} disabled={!f.title || !f.due_date}>
              Create
            </Button>
          </Group>
        </Stack>
      </Paper>
    </Stack>
  );
}
