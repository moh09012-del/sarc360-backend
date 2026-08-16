/** Mobile-first 2-step incident quick report (council flagship screen #1). */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import {
  Button, Group, Paper, Stack, Stepper, Textarea, TextInput, Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { IncidentCategorySelect, LocationSelect, SiteSelect } from "../../components/selects";

export default function IncidentNew() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [f, setF] = useState<Record<string, string | null>>({
    title: "", description: "", category_id: null,
    occurred_at: new Date().toISOString().slice(0, 16),
    site_id: null, location_id: null, immediate_actions: "",
  });
  const set = (k: string, v: string | null) => setF((x) => ({ ...x, [k]: v }));

  const create = useMutation({
    mutationFn: () =>
      api<{ id: string }>("/api/v1/hse/incidents/quick", {
        method: "POST",
        json: Object.fromEntries(Object.entries(f).filter(([, v]) => v)),
      }),
    onSuccess: (r) => {
      notifications.show({ message: "Incident reported", color: "teal" });
      navigate(`/incidents/${r.id}`);
    },
    onError: (e) =>
      notifications.show({ title: "Failed", message: (e as Error).message, color: "red" }),
  });

  return (
    <Stack maw={560}>
      <Title order={3}>Report Incident</Title>
      <Paper p="md">
        <Stepper active={step} size="sm">
          <Stepper.Step label="What happened">
            <Stack gap="sm" mt="sm">
              <TextInput label="Short title" required value={f.title ?? ""} onChange={(e) => set("title", e.currentTarget.value)} />
              <Textarea label="What happened?" required minRows={4} value={f.description ?? ""} onChange={(e) => set("description", e.currentTarget.value)} />
              <IncidentCategorySelect label="Classification" required value={f.category_id} onChange={(v) => set("category_id", v)} />
              <TextInput label="When" type="datetime-local" required value={f.occurred_at ?? ""} onChange={(e) => set("occurred_at", e.currentTarget.value)} />
              <Button fullWidth disabled={!f.title || !f.description || !f.category_id} onClick={() => setStep(1)}>
                Next
              </Button>
            </Stack>
          </Stepper.Step>
          <Stepper.Step label="Where & response">
            <Stack gap="sm" mt="sm">
              <SiteSelect label="Site" value={f.site_id} onChange={(v) => set("site_id", v)} />
              <LocationSelect label="Location" value={f.location_id} onChange={(v) => set("location_id", v)} />
              <Textarea label="Immediate actions taken" minRows={3} value={f.immediate_actions ?? ""} onChange={(e) => set("immediate_actions", e.currentTarget.value)} />
              <Group grow>
                <Button variant="default" onClick={() => setStep(0)}>
                  Back
                </Button>
                <Button onClick={() => create.mutate()} loading={create.isPending}>
                  Submit report
                </Button>
              </Group>
            </Stack>
          </Stepper.Step>
        </Stepper>
      </Paper>
    </Stack>
  );
}
