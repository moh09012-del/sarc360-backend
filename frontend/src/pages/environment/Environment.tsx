import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Checkbox, Modal, NumberInput, Select, Stack, Tabs, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ActivitySelect, SiteSelect } from "../../components/selects";

export default function Environment() {
  const qc = useQueryClient();
  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red" });
  const [aspectModal, setAspectModal] = useState(false);
  const [af, setAf] = useState<Record<string, string | boolean | null>>({
    code: "", aspect: "", impact: "", activity_id: null, site_id: null, is_significant: false,
  });
  const [wasteModal, setWasteModal] = useState(false);
  const [wf, setWf] = useState<Record<string, string | number | null>>({
    record_date: new Date().toISOString().slice(0, 10), waste_type: "non_hazardous",
    quantity: 0, unit: "kg", disposal_method: "landfill", site_id: null,
  });
  const [monModal, setMonModal] = useState(false);
  const [mf, setMf] = useState<Record<string, string | number | null>>({
    parameter: "water_consumption", measured_at: new Date().toISOString().slice(0, 16),
    value: 0, unit: "m3", limit_value: null, site_id: null,
  });

  const mk = (path: string, body: () => unknown, close: () => void, key: string) =>
    useMutation({
      mutationFn: () => api(path, { method: "POST", json: body() }),
      onSuccess: () => { close(); qc.invalidateQueries({ queryKey: [key] }); },
      onError: err,
    });
  const createAspect = mk("/api/v1/hse/environmental-aspects",
    () => Object.fromEntries(Object.entries(af).filter(([, v]) => v !== null && v !== "")),
    () => setAspectModal(false), "/api/v1/hse/environmental-aspects");
  const createWaste = mk("/api/v1/hse/waste-records",
    () => Object.fromEntries(Object.entries(wf).filter(([, v]) => v !== null && v !== "")),
    () => setWasteModal(false), "/api/v1/hse/waste-records");
  const createMon = mk("/api/v1/hse/environmental-monitoring",
    () => Object.fromEntries(Object.entries(mf).filter(([, v]) => v !== null && v !== "")),
    () => setMonModal(false), "/api/v1/hse/environmental-monitoring");

  return (
    <Tabs defaultValue="aspects">
      <Tabs.List mb="md">
        <Tabs.Tab value="aspects">Aspects & Impacts</Tabs.Tab>
        <Tabs.Tab value="waste">Waste</Tabs.Tab>
        <Tabs.Tab value="monitoring">Monitoring</Tabs.Tab>
      </Tabs.List>

      <Tabs.Panel value="aspects">
        <ListPage<any>
          title="Environmental Aspects"
          endpoint="/api/v1/hse/environmental-aspects"
          actions={<NewButton label="Aspect" onClick={() => setAspectModal(true)} />}
          columns={[
            { key: "code", label: "Code" },
            { key: "aspect", label: "Aspect" },
            { key: "impact", label: "Impact" },
            {
              key: "is_significant", label: "Significant",
              render: (r) => (r.is_significant ? <Badge color="orange" variant="light">significant</Badge> : "—"),
            },
            { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          ]}
        />
      </Tabs.Panel>

      <Tabs.Panel value="waste">
        <ListPage<any>
          title="Waste Records"
          endpoint="/api/v1/hse/waste-records"
          actions={<NewButton label="Waste record" onClick={() => setWasteModal(true)} />}
          searchable={false}
          columns={[
            { key: "record_date", label: "Date" },
            { key: "waste_type", label: "Type" },
            { key: "quantity", label: "Qty", render: (r) => `${r.quantity} ${r.unit}` },
            { key: "disposal_method", label: "Disposal" },
          ]}
        />
      </Tabs.Panel>

      <Tabs.Panel value="monitoring">
        <ListPage<any>
          title="Environmental Monitoring"
          endpoint="/api/v1/hse/environmental-monitoring"
          actions={<NewButton label="Measurement" onClick={() => setMonModal(true)} />}
          searchable={false}
          columns={[
            { key: "parameter", label: "Parameter" },
            { key: "measured_at", label: "When", render: (r) => new Date(r.measured_at).toLocaleString() },
            { key: "value", label: "Value", render: (r) => `${r.value} ${r.unit}` },
            { key: "limit_value", label: "Limit", render: (r) => r.limit_value ?? "—" },
            {
              key: "within_limit", label: "Compliant",
              render: (r) =>
                r.within_limit === null ? "—"
                  : r.within_limit ? <Badge color="teal" variant="light">✓</Badge>
                    : <Badge color="red" variant="light">breach</Badge>,
            },
          ]}
        />
      </Tabs.Panel>

      <Modal opened={aspectModal} onClose={() => setAspectModal(false)} title="New aspect">
        <Stack gap="sm">
          <TextInput label="Code" required value={String(af.code ?? "")} onChange={(e) => setAf({ ...af, code: e.currentTarget.value })} />
          <TextInput label="Aspect" required value={String(af.aspect ?? "")} onChange={(e) => setAf({ ...af, aspect: e.currentTarget.value })} />
          <TextInput label="Impact" required value={String(af.impact ?? "")} onChange={(e) => setAf({ ...af, impact: e.currentTarget.value })} />
          <ActivitySelect label="Activity" value={af.activity_id as string} onChange={(v) => setAf({ ...af, activity_id: v })} />
          <SiteSelect label="Site" value={af.site_id as string} onChange={(v) => setAf({ ...af, site_id: v })} />
          <Checkbox label="Significant aspect" checked={!!af.is_significant} onChange={(e) => setAf({ ...af, is_significant: e.currentTarget.checked })} />
          <Button disabled={!af.code || !af.aspect || !af.impact} onClick={() => createAspect.mutate()}>Create</Button>
        </Stack>
      </Modal>

      <Modal opened={wasteModal} onClose={() => setWasteModal(false)} title="Record waste">
        <Stack gap="sm">
          <TextInput label="Date" type="date" value={String(wf.record_date)} onChange={(e) => setWf({ ...wf, record_date: e.currentTarget.value })} />
          <Select label="Type" data={["hazardous", "non_hazardous", "recyclable", "domestic", "medical"]} value={wf.waste_type as string} onChange={(v) => setWf({ ...wf, waste_type: v })} />
          <NumberInput label="Quantity" min={0} value={wf.quantity as number} onChange={(v) => setWf({ ...wf, quantity: v })} />
          <Select label="Unit" data={["kg", "ton", "m3", "drum"]} value={wf.unit as string} onChange={(v) => setWf({ ...wf, unit: v })} />
          <Select label="Disposal" data={["landfill", "recycling", "incineration", "treatment", "reuse"]} value={wf.disposal_method as string} onChange={(v) => setWf({ ...wf, disposal_method: v })} />
          <SiteSelect label="Site" value={wf.site_id as string} onChange={(v) => setWf({ ...wf, site_id: v })} />
          <Button onClick={() => createWaste.mutate()}>Save</Button>
        </Stack>
      </Modal>

      <Modal opened={monModal} onClose={() => setMonModal(false)} title="Record measurement">
        <Stack gap="sm">
          <Select label="Parameter" data={["water_consumption", "energy", "diesel", "noise", "stack_emission", "dust"]} value={mf.parameter as string} onChange={(v) => setMf({ ...mf, parameter: v })} />
          <TextInput label="Measured at" type="datetime-local" value={String(mf.measured_at)} onChange={(e) => setMf({ ...mf, measured_at: e.currentTarget.value })} />
          <NumberInput label="Value" value={mf.value as number} onChange={(v) => setMf({ ...mf, value: v })} />
          <TextInput label="Unit" value={String(mf.unit)} onChange={(e) => setMf({ ...mf, unit: e.currentTarget.value })} />
          <NumberInput label="Limit (optional)" value={mf.limit_value as number} onChange={(v) => setMf({ ...mf, limit_value: v })} />
          <SiteSelect label="Site" value={mf.site_id as string} onChange={(v) => setMf({ ...mf, site_id: v })} />
          <Button onClick={() => createMon.mutate()}>Save</Button>
        </Stack>
      </Modal>
    </Tabs>
  );
}
