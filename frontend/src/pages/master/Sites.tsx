import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Modal, Select, Stack, Tabs, TextInput } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { api } from "../../api/client";
import { ListPage, NewButton } from "../../components/ListPage";
import { StatusChip } from "../../components/StatusChip";
import { SiteSelect, useOptions } from "../../components/selects";

export default function Sites() {
  const qc = useQueryClient();
  const err = (e: unknown) => notifications.show({ message: (e as Error).message, color: "red" });
  const [siteModal, setSiteModal] = useState(false);
  const [sf, setSf] = useState<Record<string, string | null>>({ code: "", name: "", site_type: "project_site", city: "" });
  const [locModal, setLocModal] = useState(false);
  const [lf, setLf] = useState<Record<string, string | null>>({ code: "", name: "", site_id: null, location_type: "area" });
  const [siteFilter, setSiteFilter] = useState<string | null>(null);
  const { data: siteOpts } = useOptions("/api/v1/hse/sites");
  const siteName = (id: string) => siteOpts?.find((s) => s.value === id)?.label ?? "";

  const createSite = useMutation({
    mutationFn: () => api("/api/v1/hse/sites", { method: "POST", json: Object.fromEntries(Object.entries(sf).filter(([, v]) => v)) }),
    onSuccess: () => { setSiteModal(false); qc.invalidateQueries({ queryKey: ["/api/v1/hse/sites"] }); qc.invalidateQueries({ queryKey: ["options"] }); },
    onError: err,
  });
  const createLoc = useMutation({
    mutationFn: () => api("/api/v1/hse/locations", { method: "POST", json: Object.fromEntries(Object.entries(lf).filter(([, v]) => v)) }),
    onSuccess: () => { setLocModal(false); qc.invalidateQueries({ queryKey: ["/api/v1/hse/locations"] }); },
    onError: err,
  });

  return (
    <Tabs defaultValue="sites">
      <Tabs.List mb="md">
        <Tabs.Tab value="sites">Sites</Tabs.Tab>
        <Tabs.Tab value="locations">Locations</Tabs.Tab>
      </Tabs.List>

      <Tabs.Panel value="sites">
        <ListPage<any>
          title="Sites"
          endpoint="/api/v1/hse/sites"
          actions={<NewButton label="Site" onClick={() => setSiteModal(true)} />}
          columns={[
            { key: "code", label: "Code" },
            { key: "name", label: "Name" },
            { key: "site_type", label: "Type" },
            { key: "city", label: "City" },
            { key: "status", label: "Status", render: (r) => <StatusChip value={r.status} /> },
          ]}
        />
      </Tabs.Panel>

      <Tabs.Panel value="locations">
        <ListPage<any>
          title="Locations"
          endpoint="/api/v1/hse/locations"
          extraParams={{ site_id: siteFilter ?? undefined }}
          actions={<NewButton label="Location" onClick={() => setLocModal(true)} />}
          filters={<SiteSelect placeholder="Site" value={siteFilter} onChange={setSiteFilter} w={200} />}
          columns={[
            { key: "code", label: "Code" },
            { key: "name", label: "Name" },
            { key: "location_type", label: "Type" },
            { key: "site_id", label: "Site", render: (r) => siteName(r.site_id) },
          ]}
        />
      </Tabs.Panel>

      <Modal opened={siteModal} onClose={() => setSiteModal(false)} title="New site">
        <Stack gap="sm">
          <TextInput label="Code" required value={sf.code ?? ""} onChange={(e) => setSf({ ...sf, code: e.currentTarget.value })} />
          <TextInput label="Name" required value={sf.name ?? ""} onChange={(e) => setSf({ ...sf, name: e.currentTarget.value })} />
          <Select label="Type" data={["plant", "project_site", "office", "camp", "warehouse"]} value={sf.site_type} onChange={(v) => setSf({ ...sf, site_type: v })} />
          <TextInput label="City" value={sf.city ?? ""} onChange={(e) => setSf({ ...sf, city: e.currentTarget.value })} />
          <Button disabled={!sf.code || !sf.name} onClick={() => createSite.mutate()}>Create</Button>
        </Stack>
      </Modal>

      <Modal opened={locModal} onClose={() => setLocModal(false)} title="New location">
        <Stack gap="sm">
          <SiteSelect label="Site" required value={lf.site_id} onChange={(v) => setLf({ ...lf, site_id: v })} />
          <TextInput label="Code" required value={lf.code ?? ""} onChange={(e) => setLf({ ...lf, code: e.currentTarget.value })} />
          <TextInput label="Name" required value={lf.name ?? ""} onChange={(e) => setLf({ ...lf, name: e.currentTarget.value })} />
          <Select label="Type" data={["area", "building", "unit", "zone", "confined_space", "height"]} value={lf.location_type} onChange={(v) => setLf({ ...lf, location_type: v })} />
          <Button disabled={!lf.site_id || !lf.code || !lf.name} onClick={() => createLoc.mutate()}>Create</Button>
        </Stack>
      </Modal>
    </Tabs>
  );
}
