/** Unified person registry — employees (projected), contractor workers, visitors. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Modal, Select, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { ContractorSelect, SiteSelect } from "../../components/selects";

interface PersonRow {
  id: string;
  person_number: string;
  full_name: string;
  person_type: string;
  job_title: string | null;
  is_active: boolean;
}

const EMPTY = { full_name: "", contractor_id: null, job_title: "", id_number: "", site_id: null };

export default function Persons() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [personType, setPersonType] = useState<string | null>(null);
  const [siteId, setSiteId] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [f, setF] = useState<Record<string, string | null>>(EMPTY);
  const set = (k: string, v: string | null) => setF((x) => ({ ...x, [k]: v }));

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/persons", {
        method: "POST",
        json: {
          person_type: "contractor",
          ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)),
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "Contractor worker created", color: "teal" });
      setModal(false);
      setF(EMPTY);
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/persons"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<PersonRow>
        title="Persons"
        endpoint="/api/v1/hse/persons"
        extraParams={{ person_type: personType ?? undefined, site_id: siteId ?? undefined }}
        actions={<NewButton label="Contractor worker" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/persons/${r.id}`)}
        filters={
          <>
            <Select
              placeholder="Type"
              data={["employee", "contractor", "visitor"]}
              value={personType}
              onChange={setPersonType}
              clearable
              w={150}
            />
            <SiteSelect placeholder="Site" value={siteId} onChange={setSiteId} w={170} />
          </>
        }
        columns={[
          { key: "person_number", label: "Person #" },
          { key: "full_name", label: "Name" },
          {
            key: "person_type",
            label: "Type",
            render: (r) => <Badge size="sm" variant="light">{r.person_type}</Badge>,
          },
          { key: "job_title", label: "Job title", render: (r) => r.job_title ?? "—" },
          {
            key: "is_active",
            label: "Active",
            render: (r) => <StatusChip value={r.is_active ? "active" : "inactive"} />,
          },
        ]}
        emptyLabel="No persons yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="New contractor worker">
        <TextInput
          label="Full name"
          required
          value={f.full_name ?? ""}
          onChange={(e) => set("full_name", e.currentTarget.value)}
        />
        <ContractorSelect
          label="Contractor"
          required
          mt="xs"
          value={f.contractor_id}
          onChange={(v) => set("contractor_id", v)}
        />
        <TextInput
          label="Job title"
          mt="xs"
          value={f.job_title ?? ""}
          onChange={(e) => set("job_title", e.currentTarget.value)}
        />
        <TextInput
          label="ID number"
          mt="xs"
          value={f.id_number ?? ""}
          onChange={(e) => set("id_number", e.currentTarget.value)}
        />
        <SiteSelect label="Site" mt="xs" value={f.site_id} onChange={(v) => set("site_id", v)} />
        <Button
          fullWidth
          mt="md"
          disabled={!f.full_name || !f.contractor_id}
          loading={create.isPending}
          onClick={() => create.mutate()}
        >
          Create
        </Button>
      </Modal>
    </>
  );
}
