/** Programmes partenaires (ex. FONAP) : vendeurs rattachés et rapport mensuel. */

export type ProgramSummary = { tag: string; vendors: number };

export type ProgramVendor = {
  vendor_id: string;
  business_name: string;
  city: string;
  activity_type: string;
  program_tag: string | null;
};

export type ProgramReportRow = {
  vendor_id: string;
  business_name: string;
  city: string;
  activity_type: string;
  formula: string;
  joined_on: string;
  products_online: number;
  views: number;
  contacts: number;
  orders: number;
  orders_delivered: number;
  sales_delivered: number;
  customers: number;
};

export type ProgramReport = {
  tag: string;
  month: string;
  rows: ProgramReportRow[];
  vendors: number;
  active_shops: number;
  products_online: number;
  views: number;
  contacts: number;
  orders: number;
  orders_delivered: number;
  sales_delivered: number;
  vendors_with_order: number;
};
