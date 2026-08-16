/** Risk register list + new-risk modal. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Group, Modal, NumberInput, Select, Text, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ActivitySelect, HazardSelect, LocationSelect, SiteSelect } from "../../components/selects";

interface RiskRow {
  id: string;
  risk_number: string;
  title: string;
  initial_score: number;
  residual_score: number | null;
  initial_level: string | null;
  residual_level: string | null;
  review_date: string | null;
  status: string;
}

const STATUSES = ["open", "under_review", "accepted", "closed"];

const EMPTY_FORM = {
  title: "",
  activity_id: null as string | null,
  site_id: null as string | null,
  location_id: null as string | null,
  hazard_id: null as string | null,
  initial_likelihood: 3 as number | string,
  initial_severity: 3 as number | string,
  cause: "",
  consequence: "",
};

export default function Risks() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [status, setStatus] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);
  const [activityId, setActivityId] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState({ ...EMPTY_FORM });

  const create = useMutation({
    mutationFn: () =>
      api<RiskRow>("/api/v1/hse/risks", {
        method: "POST",
        json: {
          title: f.title,
          activity_id: f.activity_id || undefined,
          site_id: f.site_id || undefined,
          location_id: f.location_id || undefined,
          hazard_id: f.hazard_id || undefined,
          initial_likelihood: Number(f.initial_likelihood),
          initial_severity: Number(f.initial_severity),
          cause: f.cause || undefined,
          consequence: f.consequence || undefined,
        },
      }),
    onSuccess: (res) => {
      notifications.show({ message: `Risk ${res.risk_number} created`, color: "teal" });
      setModal(false);
      setF({ ...EMPTY_FORM });
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/risks"] });
      navigate(`/risks/${res.id}`);
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<RiskRow>
        title="Risk Register"
        endpoint="/api/v1/hse/risks"
        extraParams={{
          status: status ?? undefined,
          site_id: siteId ?? undefined,
          activity_id: activityId ?? undefined,
        }}
        actions={<NewButton label="Risk" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/risks/${r.id}`)}
        filters={
          <>
            <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={170} />
            <ActivitySelect placeholder="Activity" value={activityId} onChange={setActivityId} w={170} />
            <Select placeholder="Status" data={STATUSES} value={status} onChange={setStatus} clearable w={150} />
          </>
        }
        columns={[
          { key: "risk_number", label: "Risk #" },
          { key: "title", label: "Title" },
          {
            key: "initial_score",
            label: "Initial",
            render: (r) => (
              <Group gap={6} wrap="nowrap">
                <Text size="sm">{r.initial_score}</Text>
                {r.initial_level && <StatusChip value={r.initial_level} />}
              </Group>
            ),
          },
          {
            key: "residual_score",
            label: "Residual",
            render: (r) =>
              r.residual_score == null ? (
                "—"
              ) : (
                <Group gap={6} wrap="nowrap">
                  <Text size="sm">{r.residual_score}</Text>
                  {r.residual_level && <StatusChip value={r.residual_level} />}
                </Group>
              ),
          },
          { key: "review_date", label: "Review date", render: (r) => r.review_date ?? "—" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No risks in the register yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="New risk">
        <TextInput
          label="Title"
          required
          value={f.title}
          onChange={(e) => setF({ ...f, title: e.currentTarget.value })}
        />
        <HazardSelect label="Hazard" mt="xs" value={f.hazard_id} onChange={(v) => setF({ ...f, hazard_id: v })} />
        <ActivitySelect label="Activity" mt="xs" value={f.activity_id} onChange={(v) => setF({ ...f, activity_id: v })} />
        <Group grow mt="xs">
          <SiteSelect label="Site" value={f.site_id} onChange={(v) => setF({ ...f, site_id: v })} />
          <LocationSelect label="Location" value={f.location_id} onChange={(v) => setF({ ...f, location_id: v })} />
        </Group>
        <Group grow mt="xs">
          <NumberInput
            label="Initial likelihood (1-5)"
            required
            min={1}
            max={5}
            value={f.initial_likelihood}
            onChange={(v) => setF({ ...f, initial_likelihood: v })}
          />
          <NumberInput
            label="Initial severity (1-5)"
            required
            min={1}
            max={5}
            value={f.initial_severity}
            onChange={(v) => setF({ ...f, initial_severity: v })}
          />
        </Group>
        <Textarea label="Cause" mt="xs" value={f.cause} onChange={(e) => setF({ ...f, cause: e.currentTarget.value })} />
        <Textarea
          label="Consequence"
          mt="xs"
          value={f.consequence}
          onChange={(e) => setF({ ...f, consequence: e.currentTarget.value })}
        />
        <Button
          fullWidth
          mt="md"
          loading={create.isPending}
          disabled={!f.title || !f.initial_likelihood || !f.initial_severity}
          onClick={() => create.mutate()}
        >
          Create risk
        </Button>
      </Modal>
    </>
  );
}
