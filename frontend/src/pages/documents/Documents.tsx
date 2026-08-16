import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, FileInput, Modal, Select, Stack, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";

const CATEGORIES = ["certificate", "procedure", "policy", "evidence", "photo", "permit", "report", "other"];

export default function Documents() {
  const qc = useQueryClient();
  const [category, setCategory] = useState<string | null>(null);
  const [modal, setModal] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [cat, setCat] = useState<string | null>("evidence");
  const [expiry, setExpiry] = useState("");

  const upload = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append("file", file!);
      fd.append("title", title);
      if (cat) fd.append("category", cat);
      if (expiry) fd.append("expiry_date", expiry);
      return api("/api/v1/hse/documents", { method: "POST", body: fd });
    },
    onSuccess: () => {
      setModal(false);
      setFile(null);
      setTitle("");
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/documents"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  const download = async (row: { id: string; file_name: string }) => {
    try {
      const res = await api<Response>(`/api/v1/hse/documents/${row.id}/download`, { raw: true });
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = row.file_name;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      notifications.show({ message: (e as Error).message, color: "red" });
    }
  };

  return (
    <>
      <ListPage<any>
        title="Documents"
        endpoint="/api/v1/hse/documents"
        extraParams={{ category: category ?? undefined }}
        actions={<NewButton label="Upload" onClick={() => setModal(true)} />}
        filters={<Select placeholder="Category" data={CATEGORIES} value={category} onChange={setCategory} clearable w={170} />}
        columns={[
          { key: "title", label: "Title" },
          { key: "category", label: "Category" },
          { key: "file_name", label: "File" },
          { key: "expiry_date", label: "Expiry", render: (r) => r.expiry_date ?? "—" },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          {
            key: "_d", label: "",
            render: (r) => (
              <Button size="compact-xs" variant="light" onClick={(e) => { e.stopPropagation(); download(r); }}>
                Download
              </Button>
            ),
          },
        ]}
        emptyLabel="No documents yet"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="Upload document">
        <Stack gap="sm">
          <FileInput label="File" required value={file} onChange={setFile}
                     accept="image/*,.pdf,.xlsx,.docx,.csv,.txt" />
          <TextInput label="Title" required value={title} onChange={(e) => setTitle(e.currentTarget.value)} />
          <Select label="Category" data={CATEGORIES} value={cat} onChange={setCat} />
          <TextInput label="Expiry date (certificates)" type="date" value={expiry} onChange={(e) => setExpiry(e.currentTarget.value)} />
          <Button disabled={!file || !title} loading={upload.isPending} onClick={() => upload.mutate()}>
            Upload
          </Button>
        </Stack>
      </Modal>
    </>
  );
}
