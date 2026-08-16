/**
 * New permit — smart form: selecting an activity pulls its default permit
 * type, top risks, approved JSAs and required training automatically.
 */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import {
  Alert, Badge, Button, Group, List, Paper, Select, Stack, Text, TextInput,
  Textarea, Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api, qs } from "../../api/client";
import {
  ActivitySelect, ContractorSelect, LocationSelect, PermitTypeSelect,
  PersonSelect, SiteSelect,
} from "../../components/selects";

interface Prefill {
  default_permit_type: { id: string; name: string; requires_gas_test: boolean; requires_isolation: boolean; requires_jsa: boolean } | null;
  risks: { id: string; risk_number: string; title: string; initial_score: number }[];
  approved_jsas: { id: string; jsa_number: string; title: string }[];
  required_courses: { id: string; code: string }[];
}

export default function PermitNew() {
  const navigate = useNavigate();
  const [form, setForm] = useState<Record<string, string | null>>({
    permit_type_id: null, title: "", description: "", activity_id: null,
    site_id: null, location_id: null, contractor_id: null, jsa_id: null,
    risk_id: null, receiver_person_id: null, valid_from: "", valid_to: "",
    precautions: "",
  });
  const set = (k: string, v: string | null) => setForm((f) => ({ ...f, [k]: v }));

  const { data: prefill } = useQuery({
    queryKey: ["permit-prefill", form.activity_id],
    queryFn: () => api<Prefill>(`/api/v1/hse/permits/prefill${qs({ activity_id: form.activity_id })}`),
    enabled: !!form.activity_id,
  });

  // apply prefilled type once loaded
  if (prefill?.default_permit_type && !form.permit_type_id) {
    set("permit_type_id", prefill.default_permit_type.id);
  }

  const create = useMutation({
    mutationFn: () =>
      api<{ id: string }>("/api/v1/hse/permits", {
        method: "POST",
        json: Object.fromEntries(
          Object.entries(form).filter(([, v]) => v !== null && v !== ""),
        ),
      }),
    onSuccess: (p) => {
      notifications.show({ message: "Permit created as draft", color: "teal" });
      navigate(`/permits/${p.id}`);
    },
    onError: (e) =>
      notifications.show({ title: "Could not create permit", message: (e as Error).message, color: "red" }),
  });

  return (
    <Stack maw={760}>
      <Title order={3}>New Permit to Work</Title>
      <Paper p="md">
        <Stack gap="sm">
          <ActivitySelect
            label="Activity"
            description="Selecting the activity pulls its risks, JSA and training requirements"
            value={form.activity_id}
            onChange={(v) => set("activity_id", v)}
          />
          {prefill && (
            <Alert variant="light" color="teal" title="Pulled from the activity">
              <Stack gap={4}>
                {prefill.default_permit_type && (
                  <Text size="sm">
                    Default type: <b>{prefill.default_permit_type.name}</b>{" "}
                    {prefill.default_permit_type.requires_gas_test && <Badge size="xs" color="orange">gas test</Badge>}{" "}
                    {prefill.default_permit_type.requires_isolation && <Badge size="xs" color="grape">isolation</Badge>}
                  </Text>
                )}
                {prefill.risks.length > 0 && (
                  <Text size="sm">
                    Top risks:{" "}
                    {prefill.risks.slice(0, 3).map((r) => `${r.risk_number} (${r.initial_score})`).join(", ")}
                  </Text>
                )}
                {prefill.required_courses.length > 0 && (
                  <Text size="sm">
                    Required training: {prefill.required_courses.map((c) => c.code).join(", ")}
                  </Text>
                )}
                {prefill.approved_jsas.length === 0 && (
                  <Text size="sm" c="orange">
                    No approved JSA exists for this activity yet.
                  </Text>
                )}
              </Stack>
            </Alert>
          )}
          <PermitTypeSelect label="Permit type" required value={form.permit_type_id} onChange={(v) => set("permit_type_id", v)} />
          <TextInput label="Title" required value={form.title ?? ""} onChange={(e) => set("title", e.currentTarget.value)} />
          <Textarea label="Work description" value={form.description ?? ""} onChange={(e) => set("description", e.currentTarget.value)} />
          <Group grow>
            <SiteSelect label="Site" value={form.site_id} onChange={(v) => set("site_id", v)} />
            <LocationSelect label="Location" value={form.location_id} onChange={(v) => set("location_id", v)} />
          </Group>
          <Group grow>
            <ContractorSelect label="Contractor" value={form.contractor_id} onChange={(v) => set("contractor_id", v)} />
            <PersonSelect label="Permit receiver" value={form.receiver_person_id} onChange={(v) => set("receiver_person_id", v)} />
          </Group>
          {prefill && prefill.approved_jsas.length > 0 && (
            <Select
              label="JSA"
              data={prefill.approved_jsas.map((j) => ({ value: j.id, label: `${j.jsa_number} — ${j.title}` }))}
              value={form.jsa_id}
              onChange={(v) => set("jsa_id", v)}
              clearable
            />
          )}
          {prefill && prefill.risks.length > 0 && (
            <Select
              label="Primary risk assessment"
              data={prefill.risks.map((r) => ({ value: r.id, label: `${r.risk_number} — ${r.title}` }))}
              value={form.risk_id}
              onChange={(v) => set("risk_id", v)}
              clearable
            />
          )}
          <Group grow>
            <TextInput
              label="Valid from" type="datetime-local"
              value={form.valid_from ?? ""}
              onChange={(e) => set("valid_from", e.currentTarget.value)}
            />
            <TextInput
              label="Valid to" type="datetime-local"
              value={form.valid_to ?? ""}
              onChange={(e) => set("valid_to", e.currentTarget.value)}
            />
          </Group>
          <Textarea label="Precautions" value={form.precautions ?? ""} onChange={(e) => set("precautions", e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => navigate("/permits")}>
              Cancel
            </Button>
            <Button
              onClick={() => create.mutate()}
              loading={create.isPending}
              disabled={!form.permit_type_id || !form.title}
            >
              Create draft
            </Button>
          </Group>
        </Stack>
      </Paper>
    </Stack>
  );
}
