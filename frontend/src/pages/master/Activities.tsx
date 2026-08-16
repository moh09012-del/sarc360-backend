import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Checkbox, Modal, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { PermitTypeSelect } from "../../components/selects";

export default function Activities() {
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [f, setF] = useState<Record<string, string | boolean | null>>({
    code: "", name: "", category: "", is_high_risk: false, requires_permit: false,
    default_permit_type_id: null,
  });
  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/activities", {
        method: "POST",
        json: Object.fromEntries(Object.entries(f).filter(([, v]) => v !== null && v !== "")),
      }),
    onSuccess: () => { setModal(false); qc.invalidateQueries({ queryKey: ["/api/v1/hse/activities"] }); },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<any>
        title="Activities"
        endpoint="/api/v1/hse/activities"
        actions={<NewButton label="Activity" onClick={() => setModal(true)} />}
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "category", label: "Category" },
          { key: "is_high_risk", label: "High risk", render: (r) => (r.is_high_risk ? <Badge color="red" variant="light">high risk</Badge> : "—") },
          { key: "requires_permit", label: "Permit", render: (r) => (r.requires_permit ? "required" : "—") },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="New activity">
        <Stack gap="sm">
          <TextInput label="Code" required value={String(f.code ?? "")} onChange={(e) => setF({ ...f, code: e.currentTarget.value })} />
          <TextInput label="Name" required value={String(f.name ?? "")} onChange={(e) => setF({ ...f, name: e.currentTarget.value })} />
          <TextInput label="Category" placeholder="hot_work | lifting | excavation…" value={String(f.category ?? "")} onChange={(e) => setF({ ...f, category: e.currentTarget.value })} />
          <Checkbox label="High risk activity" checked={!!f.is_high_risk} onChange={(e) => setF({ ...f, is_high_risk: e.currentTarget.checked })} />
          <Checkbox label="Requires permit to work" checked={!!f.requires_permit} onChange={(e) => setF({ ...f, requires_permit: e.currentTarget.checked })} />
          {f.requires_permit && (
            <PermitTypeSelect label="Default permit type" value={f.default_permit_type_id as string} onChange={(v) => setF({ ...f, default_permit_type_id: v })} />
          )}
          <Button disabled={!f.code || !f.name} onClick={() => create.mutate()}>Create</Button>
        </Stack>
      </Modal>
    </>
  );
}
