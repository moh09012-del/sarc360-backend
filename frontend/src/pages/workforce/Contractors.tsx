/** Contractor register — prequalification, performance, status. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Modal, Textarea, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";

interface ContractorRow {
  id: string;
  code: string;
  name: string;
  prequalification_status: string;
  prequalification_expiry: string | null;
  performance_score: string | null;
  status: string;
}

export default function Contractors() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [scope, setScope] = useState("");

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/contractors", {
        method: "POST",
        json: { code, name, scope_of_work: scope || undefined },
      }),
    onSuccess: () => {
      notifications.show({ message: "Contractor created", color: "teal" });
      setModal(false);
      setCode(""); setName(""); setScope("");
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/contractors"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<ContractorRow>
        title="Contractors"
        endpoint="/api/v1/hse/contractors"
        actions={<NewButton label="Contractor" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/contractors/${r.id}`)}
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          {
            key: "prequalification_status",
            label: "Prequalification",
            render: (r) => <StatusChip value={r.prequalification_status} />,
          },
          {
            key: "prequalification_expiry",
            label: "Prequal. expiry",
            render: (r) => r.prequalification_expiry ?? "—",
          },
          {
            key: "performance_score",
            label: "Performance",
            render: (r) => r.performance_score ?? "—",
          },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No contractors yet"
      />

      <Modal opened={modal} onClose={() => setModal(false)} title="New contractor">
        <TextInput label="Code" required value={code} onChange={(e) => setCode(e.currentTarget.value)} />
        <TextInput label="Name" required mt="xs" value={name} onChange={(e) => setName(e.currentTarget.value)} />
        <Textarea
          label="Scope of work"
          mt="xs"
          value={scope}
          onChange={(e) => setScope(e.currentTarget.value)}
        />
        <Button
          fullWidth
          mt="md"
          disabled={!code || !name}
          loading={create.isPending}
          onClick={() => create.mutate()}
        >
          Create
        </Button>
      </Modal>
    </>
  );
}
