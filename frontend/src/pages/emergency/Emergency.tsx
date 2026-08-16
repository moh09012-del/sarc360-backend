import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Modal, NumberInput, Stack, Tabs, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { SiteSelect } from "../../components/selects";

export default function Emergency() {
  const qc = useQueryClient();
  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red" });
  const [planModal, setPlanModal] = useState(false);
  const [pf, setPf] = useState<Record<string, string | null>>({ code: "", title: "", scenario_type: "", site_id: null });
  const [contactModal, setContactModal] = useState(false);
  const [cf, setCf] = useState<Record<string, string | number | null>>({ name: "", role: "", phone: "", site_id: null, priority: 1 });
  const [drillModal, setDrillModal] = useState(false);
  const [df, setDf] = useState<Record<string, string | null>>({ title: "", site_id: null, scheduled_date: "" });
  const [completeRow, setCompleteRow] = useState<{ id: string } | null>(null);
  const [comp, setComp] = useState<{ evaluation_score: number | string; evaluation_notes: string; lessons_learned: string }>({ evaluation_score: 80, evaluation_notes: "", lessons_learned: "" });

  const mk = (path: string, body: () => unknown, close: () => void, key: string) =>
    useMutation({
      mutationFn: () => api(path, { method: "POST", json: body() }),
      onSuccess: () => { close(); qc.invalidateQueries({ queryKey: [key] }); },
      onError: err,
    });

  const createPlan = mk("/api/v1/hse/emergency-plans",
    () => Object.fromEntries(Object.entries(pf).filter(([, v]) => v)),
    () => setPlanModal(false), "/api/v1/hse/emergency-plans");
  const createContact = mk("/api/v1/hse/emergency-contacts",
    () => Object.fromEntries(Object.entries(cf).filter(([, v]) => v !== null && v !== "")),
    () => setContactModal(false), "/api/v1/hse/emergency-contacts");
  const createDrill = mk("/api/v1/hse/drills",
    () => Object.fromEntries(Object.entries(df).filter(([, v]) => v)),
    () => setDrillModal(false), "/api/v1/hse/drills");
  const completeDrill = useMutation({
    mutationFn: () => api(`/api/v1/hse/drills/${completeRow!.id}/complete`, { method: "POST", json: comp }),
    onSuccess: () => { setCompleteRow(null); qc.invalidateQueries({ queryKey: ["/api/v1/hse/drills"] }); },
    onError: err,
  });

  return (
    <Tabs defaultValue="drills">
      <Tabs.List mb="md">
        <Tabs.Tab value="drills">Drills</Tabs.Tab>
        <Tabs.Tab value="plans">Plans</Tabs.Tab>
        <Tabs.Tab value="contacts">Contacts</Tabs.Tab>
      </Tabs.List>

      <Tabs.Panel value="drills">
        <ListPage<any>
          title="Emergency Drills"
          endpoint="/api/v1/hse/drills"
          actions={<NewButton label="Drill" onClick={() => setDrillModal(true)} />}
          columns={[
            { key: "drill_number", label: "#" },
            { key: "title", label: "Title" },
            { key: "scheduled_date", label: "Scheduled" },
            { key: "evaluation_score", label: "Score", render: (r) => r.evaluation_score ?? "—" },
            { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
            {
              key: "_c", label: "",
              render: (r) =>
                r.status === "planned" ? (
                  <Button size="compact-xs" variant="light" onClick={(e) => { e.stopPropagation(); setCompleteRow(r); }}>
                    Complete
                  </Button>
                ) : null,
            },
          ]}
          emptyLabel="No drills planned"
        />
      </Tabs.Panel>

      <Tabs.Panel value="plans">
        <ListPage<any>
          title="Emergency Plans"
          endpoint="/api/v1/hse/emergency-plans"
          actions={<NewButton label="Plan" onClick={() => setPlanModal(true)} />}
          columns={[
            { key: "code", label: "Code" },
            { key: "title", label: "Title" },
            { key: "scenario_type", label: "Scenario" },
            { key: "review_date", label: "Review due" },
            { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          ]}
        />
      </Tabs.Panel>

      <Tabs.Panel value="contacts">
        <ListPage<any>
          title="Emergency Contacts"
          endpoint="/api/v1/hse/emergency-contacts"
          actions={<NewButton label="Contact" onClick={() => setContactModal(true)} />}
          searchable={false}
          columns={[
            { key: "priority", label: "Priority" },
            { key: "name", label: "Name" },
            { key: "role", label: "Role" },
            { key: "phone", label: "Phone" },
          ]}
        />
      </Tabs.Panel>

      <Modal opened={drillModal} onClose={() => setDrillModal(false)} title="Plan drill">
        <Stack gap="sm">
          <TextInput label="Title" required value={df.title ?? ""} onChange={(e) => setDf({ ...df, title: e.currentTarget.value })} />
          <SiteSelect label="Site" value={df.site_id} onChange={(v) => setDf({ ...df, site_id: v })} />
          <TextInput label="Scheduled date" type="date" value={df.scheduled_date ?? ""} onChange={(e) => setDf({ ...df, scheduled_date: e.currentTarget.value })} />
          <Button disabled={!df.title} onClick={() => createDrill.mutate()}>Create</Button>
        </Stack>
      </Modal>

      <Modal opened={!!completeRow} onClose={() => setCompleteRow(null)} title="Complete drill">
        <Stack gap="sm">
          <NumberInput label="Evaluation score (0-100)" min={0} max={100} value={comp.evaluation_score} onChange={(v) => setComp({ ...comp, evaluation_score: v })} />
          <Textarea label="Evaluation notes" value={comp.evaluation_notes} onChange={(e) => setComp({ ...comp, evaluation_notes: e.currentTarget.value })} />
          <Textarea label="Lessons learned" value={comp.lessons_learned} onChange={(e) => setComp({ ...comp, lessons_learned: e.currentTarget.value })} />
          <Button onClick={() => completeDrill.mutate()} loading={completeDrill.isPending}>Save</Button>
        </Stack>
      </Modal>

      <Modal opened={planModal} onClose={() => setPlanModal(false)} title="New emergency plan">
        <Stack gap="sm">
          <TextInput label="Code" required value={pf.code ?? ""} onChange={(e) => setPf({ ...pf, code: e.currentTarget.value })} />
          <TextInput label="Title" required value={pf.title ?? ""} onChange={(e) => setPf({ ...pf, title: e.currentTarget.value })} />
          <TextInput label="Scenario type" placeholder="fire | medical | spill | evacuation" value={pf.scenario_type ?? ""} onChange={(e) => setPf({ ...pf, scenario_type: e.currentTarget.value })} />
          <SiteSelect label="Site" value={pf.site_id} onChange={(v) => setPf({ ...pf, site_id: v })} />
          <Button disabled={!pf.code || !pf.title} onClick={() => createPlan.mutate()}>Create</Button>
        </Stack>
      </Modal>

      <Modal opened={contactModal} onClose={() => setContactModal(false)} title="New emergency contact">
        <Stack gap="sm">
          <TextInput label="Name" required value={String(cf.name ?? "")} onChange={(e) => setCf({ ...cf, name: e.currentTarget.value })} />
          <TextInput label="Role" value={String(cf.role ?? "")} onChange={(e) => setCf({ ...cf, role: e.currentTarget.value })} />
          <TextInput label="Phone" required value={String(cf.phone ?? "")} onChange={(e) => setCf({ ...cf, phone: e.currentTarget.value })} />
          <NumberInput label="Priority" min={1} value={cf.priority as number} onChange={(v) => setCf({ ...cf, priority: v })} />
          <Button disabled={!cf.name || !cf.phone} onClick={() => createContact.mutate()}>Create</Button>
        </Stack>
      </Modal>
    </Tabs>
  );
}
