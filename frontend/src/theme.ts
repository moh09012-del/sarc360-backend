/** PHEHSE 360 — Mantine theme: professional enterprise HSE look. */
import { createTheme, type MantineColorsTuple } from "@mantine/core";

// Deep teal-green primary — safety-sector identity without alarm-color noise.
const brand: MantineColorsTuple = [
  "#e6f7f4",
  "#cceee8",
  "#99ddd1",
  "#66ccba",
  "#3fbca6",
  "#26b298",
  "#0e9c85",
  "#0a7b69",
  "#075c4f",
  "#043d35",
];

export const theme = createTheme({
  primaryColor: "brand",
  colors: { brand },
  fontFamily:
    "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
  headings: { fontWeight: "600" },
  defaultRadius: "md",
  components: {
    Table: { defaultProps: { striped: true, highlightOnHover: true, withTableBorder: true } },
    Card: { defaultProps: { withBorder: true, radius: "md" } },
    Paper: { defaultProps: { withBorder: true, radius: "md" } },
  },
});

/** Status → badge color, shared by every module. */
export const STATUS_COLORS: Record<string, string> = {
  // generic
  active: "teal", inactive: "gray", draft: "gray", open: "blue",
  in_progress: "indigo", completed: "teal", verified: "cyan", closed: "green",
  cancelled: "gray", rejected: "red", pending: "yellow",
  // permits
  submitted: "yellow", approved: "lime", issued: "teal", suspended: "orange",
  // incidents
  reported: "orange", under_investigation: "indigo", pending_approval: "yellow",
  // training
  compliant: "teal", expiring: "yellow", expired: "red", not_trained: "gray",
  // inspections
  scheduled: "blue",
  // risk levels
  low: "teal", medium: "yellow", high: "orange", critical: "red",
  // compliance
  partial: "yellow", non_compliant: "red", not_evaluated: "gray",
  needs_verification: "grape", not_applicable: "gray",
  // findings
  nc_major: "red", nc_minor: "orange", observation: "yellow", ofi: "blue",
  actioned: "indigo",
  // misc
  pass: "teal", fail: "red", planned: "blue", reporting: "yellow", held: "indigo",
};
