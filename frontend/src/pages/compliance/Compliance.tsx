import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Modal, Select, Stack, Tabs, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { EntitySelect } from "../../components/selects";

interface ReqRow {
  id: string; clause_ref: string | null; title: string;
  compliance_status: string; review_date: string | null;
}
interface StdRow {
  id: string; code: string; name: string; category: string | null; is_verified: boolean;
}

export default function Compliance() {
  const qc = useQueryClient();
  const [standardId, setStandardId] = useState<string | null>(null);
  const [statusF, setStatusF] = useState<string | null>(null);
  const [evalRow, setEvalRow] = useState<ReqRow | null>(null);
  const [evalForm, setEvalForm] = useState({ compliance_status: "compliant", gap_description: "", review_date: "" });
  const [newModal, setNewModal] = useState(false);
  const [nf, setNf] = useState<Record<string, string | null>>({ standard_id: null, title: "", clause_ref: "", description: "" });
  const [stdModal, setStdModal] = useState(false);
  const [sf, setSf] = useState({ code: "", name: "", category: "company" });

  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red" });
  const refresh = () => qc.invalidateQueries({ queryKey: ["/api/v1/hse/compliance-requirements"] });

  const evaluate = useMutation({
    mutationFn: () =>
      api(`/api/v1/hse/compliance-requirements/${evalRow!.id}/evaluate`, {
        method: "POST",
        json: {
          compliance_status: evalForm.compliance_status,
          gap_description: evalForm.gap_description || undefined,
          review_date: evalForm.review_date || undefined,
        },
      }),
    onSuccess: () => { setEvalRow(null); refresh(); },
    onError: err,
  });
  const createReq = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/compliance-requirements", {
        method: "POST",
        json: Object.fromEntries(Object.entries(nf).filter(([, v]) => v)),
      }),
    onSuccess: () => { setNewModal(false); refresh(); },
    onError: err,
  });
  const createStd = useMutation({
    mutationFn: () => api("/api/v1/hse/compliance-standards", { method: "POST", json: sf }),
    onSuccess: () => {
      setStdModal(false);
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/compliance-standards"] });
    },
    onError: err,
  });

  return (
    <Tabs defaultValue="requirements">
      <Tabs.List mb="md">
        <Tabs.Tab value="requirements">Requirements</Tabs.Tab>
        <Tabs.Tab value="standards">Standards</Tabs.Tab>
      </Tabs.List>

      <Tabs.Panel value="requirements">
        <ListPage<ReqRow>
          title="Compliance Register"
          endpoint="/api/v1/hse/compliance-requirements"
          extraParams={{ standard_id: standardId ?? undefined, compliance_status: statusF ?? undefined }}
          actions={<NewButton label="Requirement" onClick={() => setNewModal(true)} />}
          filters={
            <>
              <EntitySelect placeholder="Standard" endpoint="/api/v1/hse/compliance-standards" value={standardId} onChange={setStandardId} w={220} />
              <Select placeholder="Status" data={["compliant", "partial", "non_compliant", "not_evaluated", "needs_verification", "not_applicable"]} value={statusF} onChange={setStatusF} clearable w={180} />
            </>
          }
          columns={[
            { key: "clause_ref", label: "Clause", render: (r) => r.clause_ref ?? "—" },
            { key: "title", label: "Requirement" },
            { key: "compliance_status", label: "Status", render: (r) => <StatusChip value={r.compliance_status} /> },
            { key: "review_date", label: "Review due" },
            {
              key: "_e", label: "",
              render: (r) => (
                <Button size="compact-xs" variant="light" onClick={(e) => { e.stopPropagation(); setEvalRow(r); }}>
                  Evaluate
                </Button>
              ),
            },
          ]}
          emptyLabel="No compliance requirements yet"
        />
      </Tabs.Panel>

      <Tabs.Panel value="standards">
        <ListPage<StdRow>
          title="Standards & Regulations"
          endpoint="/api/v1/hse/compliance-standards"
          actions={<NewButton label="Standard" onClick={() => setStdModal(true)} />}
          columns={[
            { key: "code", label: "Code" },
            { key: "name", label: "Name" },
            { key: "category", label: "Category" },
            {
              key: "is_verified", label: "Verified",
              render: (r) =>
                r.is_verified ? <Badge color="teal" variant="light">verified</Badge>
                  : <Badge color="grape" variant="light">needs verification</Badge>,
            },
          ]}
        />
      </Tabs.Panel>

      <Modal opened={!!evalRow} onClose={() => setEvalRow(null)} title={`Evaluate: ${evalRow?.title ?? ""}`}>
        <Stack gap="sm">
          <Select label="Compliance status" data={["compliant", "partial", "non_compliant", "not_applicable", "needs_verification"]} value={evalForm.compliance_status} onChange={(v) => setEvalForm({ ...evalForm, compliance_status: v ?? "compliant" })} />
          <Textarea label="Gap description" value={evalForm.gap_description} onChange={(e) => setEvalForm({ ...evalForm, gap_description: e.currentTarget.value })} />
          <TextInput label="Next review date" type="date" value={evalForm.review_date} onChange={(e) => setEvalForm({ ...evalForm, review_date: e.currentTarget.value })} />
          <Button onClick={() => evaluate.mutate()} loading={evaluate.isPending}>Save evaluation</Button>
        </Stack>
      </Modal>

      <Modal opened={newModal} onClose={() => setNewModal(false)} title="New requirement">
        <Stack gap="sm">
          <EntitySelect label="Standard" endpoint="/api/v1/hse/compliance-standards" value={nf.standard_id} onChange={(v) => setNf({ ...nf, standard_id: v })} />
          <TextInput label="Clause ref" value={nf.clause_ref ?? ""} onChange={(e) => setNf({ ...nf, clause_ref: e.currentTarget.value })} />
          <TextInput label="Title" required value={nf.title ?? ""} onChange={(e) => setNf({ ...nf, title: e.currentTarget.value })} />
          <Textarea label="Description" value={nf.description ?? ""} onChange={(e) => setNf({ ...nf, description: e.currentTarget.value })} />
          <Button disabled={!nf.standard_id || !nf.title} onClick={() => createReq.mutate()}>Create</Button>
        </Stack>
      </Modal>

      <Modal opened={stdModal} onClose={() => setStdModal(false)} title="New standard">
        <Stack gap="sm">
          <TextInput label="Code" required value={sf.code} onChange={(e) => setSf({ ...sf, code: e.currentTarget.value })} />
          <TextInput label="Name" required value={sf.name} onChange={(e) => setSf({ ...sf, name: e.currentTarget.value })} />
          <Select label="Category" data={["iso", "regulatory", "environmental", "company", "site"]} value={sf.category} onChange={(v) => setSf({ ...sf, category: v ?? "company" })} />
          <Button disabled={!sf.code || !sf.name} onClick={() => createStd.mutate()}>Create</Button>
        </Stack>
      </Modal>
    </Tabs>
  );
}
