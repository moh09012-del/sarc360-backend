import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Modal, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { SiteSelect } from "../../components/selects";

export default function Assets() {
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [f, setF] = useState<Record<string, string | null>>({
    code: "", name: "", asset_type: "", site_id: null, serial_number: "",
    certification_expiry: "", next_inspection_date: "",
  });
  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/assets", {
        method: "POST",
        json: Object.fromEntries(Object.entries(f).filter(([, v]) => v)),
      }),
    onSuccess: () => { setModal(false); qc.invalidateQueries({ queryKey: ["/api/v1/hse/assets"] }); },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<any>
        title="Assets"
        endpoint="/api/v1/hse/assets"
        actions={<NewButton label="Asset" onClick={() => setModal(true)} />}
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "asset_type", label: "Type" },
          { key: "certification_expiry", label: "Cert expiry" },
          { key: "next_inspection_date", label: "Next inspection" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="New asset">
        <Stack gap="sm">
          <TextInput label="Code" required value={f.code ?? ""} onChange={(e) => setF({ ...f, code: e.currentTarget.value })} />
          <TextInput label="Name" required value={f.name ?? ""} onChange={(e) => setF({ ...f, name: e.currentTarget.value })} />
          <TextInput label="Type" placeholder="crane | scaffold | vehicle…" value={f.asset_type ?? ""} onChange={(e) => setF({ ...f, asset_type: e.currentTarget.value })} />
          <SiteSelect label="Site" value={f.site_id} onChange={(v) => setF({ ...f, site_id: v })} />
          <TextInput label="Serial number" value={f.serial_number ?? ""} onChange={(e) => setF({ ...f, serial_number: e.currentTarget.value })} />
          <TextInput label="Certification expiry" type="date" value={f.certification_expiry ?? ""} onChange={(e) => setF({ ...f, certification_expiry: e.currentTarget.value })} />
          <TextInput label="Next inspection" type="date" value={f.next_inspection_date ?? ""} onChange={(e) => setF({ ...f, next_inspection_date: e.currentTarget.value })} />
          <Button disabled={!f.code || !f.name} onClick={() => create.mutate()}>Create</Button>
        </Stack>
      </Modal>
    </>
  );
}
