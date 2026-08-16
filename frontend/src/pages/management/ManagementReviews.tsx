import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Button, Modal, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";

export default function ManagementReviews() {
  const navigate = useNavigate();
  const [modal, setModal] = useState(false);
  const [f, setF] = useState({ title: "", period_start: "", period_end: "" });

  const create = useMutation({
    mutationFn: () => api<{ id: string }>("/api/v1/hse/management-reviews", { method: "POST", json: f }),
    onSuccess: (r) => navigate(`/management-reviews/${r.id}`),
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<any>
        title="Management Reviews"
        endpoint="/api/v1/hse/management-reviews"
        actions={<NewButton label="Review" onClick={() => setModal(true)} />}
        onRowClick={(r) => navigate(`/management-reviews/${r.id}`)}
        searchable={false}
        columns={[
          { key: "review_number", label: "#" },
          { key: "title", label: "Title" },
          { key: "period_start", label: "From" },
          { key: "period_end", label: "To" },
          { key: "meeting_date", label: "Meeting" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
        ]}
        emptyLabel="No management reviews yet"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="New management review">
        <Stack gap="sm">
          <TextInput label="Title" required value={f.title} onChange={(e) => setF({ ...f, title: e.currentTarget.value })} />
          <TextInput label="Period start" type="date" required value={f.period_start} onChange={(e) => setF({ ...f, period_start: e.currentTarget.value })} />
          <TextInput label="Period end" type="date" required value={f.period_end} onChange={(e) => setF({ ...f, period_end: e.currentTarget.value })} />
          <Button disabled={!f.title || !f.period_start || !f.period_end} onClick={() => create.mutate()}>
            Create
          </Button>
        </Stack>
      </Modal>
    </>
  );
}
