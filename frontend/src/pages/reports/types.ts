export interface CatalogueItem { id: string; title: string; description: string; filters: string[] }
export interface Section { key: string; kind: "table"; title: string; columns: { key: string; label: string }[]; rows: Record<string, string | number | boolean | null>[]; note: string | null }
export interface Report {
  report_id: string; title: string; generated_at: string; period: { label: string; date_from: string | null; date_to: string | null };
  filters: Record<string, string>; ignored_filters: string[]; data_basis: { demo_tasks?: number; user_entered_tasks?: number; note: string };
  sections: Section[]; kpi_definitions: { name: string; formula: string; source: string }[]; data_notes: string[];
}
export const PREVIEW_ROW_CAP = 200;
