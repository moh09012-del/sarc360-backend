/** PPE — catalogue with stock levels + stock-aware issue/return lifecycle. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Button, Checkbox, Modal, NumberInput, Select, Tabs, Text, TextInput,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { EntitySelect, PersonSelect, useOptions } from "../../components/selects";

const PPE_CATEGORIES = ["head", "eye", "hand", "foot", "fall", "respiratory", "body", "hearing"];

interface ItemRow {
  id: string;
  code: string;
  name: string;
  category: string | null;
  stock_quantity: number;
  min_stock: number;
}

interface IssueRow {
  id: string;
  ppe_item_id: string;
  person_id: string;
  issue_date: string;
  replacement_due: string | null;
  status: string;
}

function CatalogueTab() {
  const qc = useQueryClient();
  const [modal, setModal] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const [lifespan, setLifespan] = useState<number | string>("");
  const [stock, setStock] = useState<number | string>(0);
  const [minStock, setMinStock] = useState<number | string>(0);

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/ppe-items", {
        method: "POST",
        json: {
          code,
          name,
          category: category ?? undefined,
          lifespan_months: lifespan === "" ? undefined : Number(lifespan),
          stock_quantity: Number(stock) || 0,
          min_stock: Number(minStock) || 0,
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "PPE item created", color: "teal" });
      setModal(false);
      setCode(""); setName(""); setCategory(null); setLifespan(""); setStock(0); setMinStock(0);
      qc.invalidateQueries({ queryKey: ["/api/v1/hse/ppe-items"] });
    },
    onError: (e) => notifications.show({ message: (e as Error).message, color: "red" }),
  });

  return (
    <>
      <ListPage<ItemRow>
        title="PPE Catalogue"
        endpoint="/api/v1/hse/ppe-items"
        actions={<NewButton label="Item" onClick={() => setModal(true)} />}
        columns={[
          { key: "code", label: "Code" },
          { key: "name", label: "Name" },
          { key: "category", label: "Category", render: (r) => r.category ?? "—" },
          {
            key: "stock_quantity",
            label: "Stock",
            render: (r) => (
              <Text size="sm" c={r.stock_quantity < r.min_stock ? "red" : undefined} fw={r.stock_quantity < r.min_stock ? 600 : undefined}>
                {r.stock_quantity}
              </Text>
            ),
          },
          { key: "min_stock", label: "Min stock" },
        ]}
        emptyLabel="No PPE items yet"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="New PPE item">
        <TextInput label="Code" required value={code} onChange={(e) => setCode(e.currentTarget.value)} />
        <TextInput label="Name" required mt="xs" value={name} onChange={(e) => setName(e.currentTarget.value)} />
        <Select label="Category" mt="xs" data={PPE_CATEGORIES} value={category} onChange={setCategory} clearable />
        <NumberInput label="Lifespan (months)" mt="xs" min={1} value={lifespan} onChange={setLifespan} />
        <NumberInput label="Stock quantity" mt="xs" min={0} value={stock} onChange={setStock} />
        <NumberInput label="Min stock" mt="xs" min={0} value={minStock} onChange={setMinStock} />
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

function IssuesTab() {
  const qc = useQueryClient();
  const [dueOnly, setDueOnly] = useState(false);
  const [modal, setModal] = useState(false);
  const [personId, setPersonId] = useState<string | null>(null);
  const [itemId, setItemId] = useState<string | null>(null);
  const [issueDate, setIssueDate] = useState("");
  const [quantity, setQuantity] = useState<number | string>(1);

  const { data: personOpts } = useOptions("/api/v1/hse/persons", "full_name");
  const { data: itemOpts } = useOptions("/api/v1/hse/ppe-items");
  const personName = (id: string) => personOpts?.find((o) => o.value === id)?.label ?? id;
  const itemName = (id: string) => itemOpts?.find((o) => o.value === id)?.label ?? id;

  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["/api/v1/hse/ppe-issues"] });
    qc.invalidateQueries({ queryKey: ["/api/v1/hse/ppe-items"] });
  };
  const err = (e: unknown) =>
    notifications.show({ message: (e as Error).message, color: "red", autoClose: 8000 });

  const create = useMutation({
    mutationFn: () =>
      api("/api/v1/hse/ppe-issues", {
        method: "POST",
        json: {
          person_id: personId,
          ppe_item_id: itemId,
          issue_date: issueDate || undefined,
          quantity: Number(quantity) || 1,
        },
      }),
    onSuccess: () => {
      notifications.show({ message: "PPE issued", color: "teal" });
      setModal(false);
      setPersonId(null); setItemId(null); setIssueDate(""); setQuantity(1);
      refresh();
    },
    onError: err,
  });

  const doReturn = useMutation({
    mutationFn: (id: string) =>
      api(`/api/v1/hse/ppe-issues/${id}/return`, { method: "POST" }),
    onSuccess: () => {
      notifications.show({ message: "PPE returned to stock", color: "teal" });
      refresh();
    },
    onError: err,
  });

  return (
    <>
      <ListPage<IssueRow>
        title="PPE Issues"
        endpoint="/api/v1/hse/ppe-issues"
        searchable={false}
        extraParams={{ due_for_replacement: dueOnly || undefined }}
        actions={<NewButton label="Issue" onClick={() => setModal(true)} />}
        filters={
          <Checkbox
            label="Due for replacement"
            checked={dueOnly}
            onChange={(e) => setDueOnly(e.currentTarget.checked)}
          />
        }
        columns={[
          { key: "person_id", label: "Person", render: (r) => personName(r.person_id) },
          { key: "ppe_item_id", label: "Item", render: (r) => itemName(r.ppe_item_id) },
          { key: "issue_date", label: "Issued" },
          {
            key: "replacement_due",
            label: "Replacement due",
            render: (r) => r.replacement_due ?? "—",
          },
          { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          {
            key: "_return",
            label: "",
            render: (r) =>
              r.status === "issued" ? (
                <Button
                  size="compact-xs"
                  variant="light"
                  loading={doReturn.isPending && doReturn.variables === r.id}
                  onClick={() => doReturn.mutate(r.id)}
                >
                  Return
                </Button>
              ) : null,
          },
        ]}
        emptyLabel="No PPE issues"
      />
      <Modal opened={modal} onClose={() => setModal(false)} title="Issue PPE">
        <PersonSelect label="Person" value={personId} onChange={setPersonId} />
        <EntitySelect
          endpoint="/api/v1/hse/ppe-items"
          label="PPE item"
          mt="xs"
          value={itemId}
          onChange={setItemId}
        />
        <TextInput
          label="Issue date"
          type="date"
          mt="xs"
          value={issueDate}
          onChange={(e) => setIssueDate(e.currentTarget.value)}
        />
        <NumberInput label="Quantity" mt="xs" min={1} value={quantity} onChange={setQuantity} />
        <Button
          fullWidth
          mt="md"
          disabled={!personId || !itemId}
          loading={create.isPending}
          onClick={() => create.mutate()}
        >
          Issue
        </Button>
      </Modal>
    </>
  );
}

export default function PPE() {
  return (
    <Tabs defaultValue="catalogue" keepMounted={false}>
      <Tabs.List mb="md">
        <Tabs.Tab value="catalogue">Catalogue</Tabs.Tab>
        <Tabs.Tab value="issues">Issues</Tabs.Tab>
      </Tabs.List>
      <Tabs.Panel value="catalogue">
        <CatalogueTab />
      </Tabs.Panel>
      <Tabs.Panel value="issues">
        <IssuesTab />
      </Tabs.Panel>
    </Tabs>
  );
}
