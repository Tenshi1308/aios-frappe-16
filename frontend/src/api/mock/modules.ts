import type {
  BootstrapData,
  BrandSettingsData,
  ClientStaffAndRecipientsData,
  ClientStaffUser,
  CommandActionGroup,
  CommandActionItem,
  ConversationSettingsData,
  CreateClientStaffResponse,
  DetectorSchedule,
  DetectorSchedulesData,
  DocumentDetailData,
  DomainDetailData,
  DomainMeta,
  HandoffMode,
  ModuleDetailData,
  ModuleFilters,
  ModuleListData,
  ModuleMeta,
  ModuleRow,
  ModulesApi,
  RegenerateStaffInviteResponse,
  SalesCommandCenterData,
  SalesCommandCenterQuery,
  SearchResult,
  SettingsBrand,
  SettingsData,
  SettingsTheme,
} from '../../types';
import { ALLOWED_BRANDS, ALLOWED_THEMES, normalizeBrand, normalizeTheme } from '../../utils/theme';

let mockThemeValue: SettingsTheme = 'Automatic';
let mockBrandValue: SettingsBrand = 'finto';
let mockCompanyPersona = '';
let mockHandoffMode: HandoffMode = 'confirm';

const MOCK_DOMAINS: DomainMeta[] = [
  {
    key: 'sales',
    label: 'Sales',
    icon: 'tag',
    color_token: 'domain-sales',
    module_count: 7,
  },
  {
    key: 'finance',
    label: 'Finance',
    icon: 'wallet',
    color_token: 'domain-finance',
    module_count: 3,
  },
  {
    key: 'accounting',
    label: 'Accounting',
    icon: 'wallet',
    color_token: 'domain-accounting',
    module_count: 4,
  },
  {
    key: 'purchasing',
    label: 'Purchasing',
    icon: 'cart',
    color_token: 'domain-purchasing',
    module_count: 3,
  },
];

const MOCK_MODULES: ModuleMeta[] = [
  {
    key: 'sales_invoice',
    label: 'Sales Invoice',
    group: 'Sales',
    icon: 'file',
    doctype: 'Sales Invoice',
    columns: [
      { key: 'name', label: 'Nomor', field: 'name', format: 'text' },
      { key: 'posting_date', label: 'Tanggal', field: 'posting_date', format: 'date' },
      { key: 'customer', label: 'Customer', field: 'customer_name', format: 'text' },
      { key: 'status', label: 'Status', field: 'status', format: 'text' },
      { key: 'base_grand_total', label: 'Total', field: 'base_grand_total', format: 'currency' },
    ],
    filters: [
      { key: 'date_from', label: 'Dari tanggal', type: 'date' },
      { key: 'date_to', label: 'Sampai tanggal', type: 'date' },
      { key: 'status', label: 'Status', type: 'text' },
      { key: 'party', label: 'Customer', type: 'text' },
      { key: 'name', label: 'Nomor', type: 'text' },
    ],
    preset_labels: [
      { key: 'current_month', label: 'Bulan ini' },
      { key: 'unpaid', label: 'Belum dibayar' },
    ],
    cards: [
      { key: 'submitted_count', label: 'Invoice terbit', format: 'number', scope: 'company' },
      { key: 'submitted_total', label: 'Total invoice', format: 'currency', scope: 'company' },
    ],
    has_detail: true,
  },
  {
    key: 'sales_order',
    label: 'Sales Order',
    group: 'Sales',
    icon: 'file',
    doctype: 'Sales Order',
    columns: [
      { key: 'name', label: 'Nomor', field: 'name', format: 'text' },
      { key: 'date', label: 'Tanggal', field: 'transaction_date', format: 'date' },
      { key: 'party', label: 'Customer', field: 'customer_name', format: 'text' },
      { key: 'status', label: 'Status', field: 'status', format: 'text' },
      { key: 'amount', label: 'Total', field: 'base_grand_total', format: 'currency' },
    ],
    filters: [
      { key: 'date_from', label: 'Dari tanggal', type: 'date' },
      { key: 'date_to', label: 'Sampai tanggal', type: 'date' },
      { key: 'status', label: 'Status', type: 'text' },
      { key: 'party', label: 'Customer', type: 'text' },
      { key: 'name', label: 'Nomor', type: 'text' },
    ],
    preset_labels: [
      { key: 'open_orders', label: 'Order aktif' },
      { key: 'pending_delivery', label: 'Pending kirim' },
    ],
    cards: [
      { key: 'count', label: 'Order terbit', format: 'number', scope: 'company' },
      { key: 'total', label: 'Total order', format: 'currency', scope: 'company' },
    ],
    has_detail: true,
  },
  {
    key: 'quotation',
    label: 'Quotation',
    group: 'Sales',
    icon: 'file',
    doctype: 'Quotation',
    columns: [
      { key: 'name', label: 'Nomor', field: 'name', format: 'text' },
      { key: 'date', label: 'Tanggal', field: 'transaction_date', format: 'date' },
      { key: 'party', label: 'Customer', field: 'customer_name', format: 'text' },
      { key: 'status', label: 'Status', field: 'status', format: 'text' },
      { key: 'amount', label: 'Total', field: 'base_grand_total', format: 'currency' },
    ],
    filters: [
      { key: 'date_from', label: 'Dari tanggal', type: 'date' },
      { key: 'date_to', label: 'Sampai tanggal', type: 'date' },
      { key: 'status', label: 'Status', type: 'text' },
      { key: 'party', label: 'Customer', type: 'text' },
      { key: 'name', label: 'Nomor', type: 'text' },
    ],
    preset_labels: [
      { key: 'converted_90d', label: 'Terkonversi (90 hari)' },
      { key: 'open_pending', label: 'Menunggu tindak lanjut' },
    ],
    cards: [
      { key: 'count', label: 'Quotation terbit', format: 'number', scope: 'company' },
      { key: 'total', label: 'Total quotation', format: 'currency', scope: 'company' },
    ],
    has_detail: true,
  },
  {
    key: 'delivery_note',
    label: 'Delivery Note',
    group: 'Sales',
    icon: 'file',
    doctype: 'Delivery Note',
    columns: [
      { key: 'name', label: 'Nomor', field: 'name', format: 'text' },
      { key: 'date', label: 'Tanggal', field: 'posting_date', format: 'date' },
      { key: 'party', label: 'Customer', field: 'customer_name', format: 'text' },
      { key: 'status', label: 'Status', field: 'status', format: 'text' },
      { key: 'amount', label: 'Total', field: 'base_grand_total', format: 'currency' },
    ],
    filters: [
      { key: 'date_from', label: 'Dari tanggal', type: 'date' },
      { key: 'date_to', label: 'Sampai tanggal', type: 'date' },
      { key: 'status', label: 'Status', type: 'text' },
      { key: 'party', label: 'Customer', type: 'text' },
      { key: 'name', label: 'Nomor', type: 'text' },
    ],
    preset_labels: [{ key: 'pending_billing', label: 'Pending tagih' }],
    cards: [
      { key: 'count', label: 'Surat jalan terbit', format: 'number', scope: 'company' },
      { key: 'total', label: 'Total surat jalan', format: 'currency', scope: 'company' },
    ],
    has_detail: true,
  },
  {
    key: 'customer',
    label: 'Customer',
    group: 'Sales',
    icon: 'users',
    doctype: 'Customer',
    columns: [
      { key: 'name', label: 'ID', field: 'name', format: 'text' },
      { key: 'party', label: 'Nama customer', field: 'customer_name', format: 'text' },
      { key: 'status', label: 'Nonaktif', field: 'disabled', format: 'boolean' },
    ],
    filters: [{ key: 'name', label: 'ID', type: 'text' }],
    cards: [{ key: 'count', label: 'Customer aktif di site', format: 'number', scope: 'site' }],
    has_detail: true,
  },
  {
    key: 'item',
    label: 'Item',
    group: 'Sales',
    icon: 'folder',
    doctype: 'Item',
    columns: [
      { key: 'name', label: 'ID', field: 'name', format: 'text' },
      { key: 'party', label: 'Nama item', field: 'item_name', format: 'text' },
      { key: 'group', label: 'Grup item', field: 'item_group', format: 'text' },
      { key: 'status', label: 'Nonaktif', field: 'disabled', format: 'boolean' },
    ],
    filters: [{ key: 'name', label: 'ID', type: 'text' }],
    cards: [{ key: 'count', label: 'Item aktif di site', format: 'number', scope: 'site' }],
    has_detail: true,
  },
  {
    key: 'item_price',
    label: 'Item Price',
    group: 'Sales',
    icon: 'folder',
    doctype: 'Item Price',
    columns: [
      { key: 'name', label: 'ID', field: 'name', format: 'text' },
      { key: 'party', label: 'Nama item', field: 'item_name', format: 'text' },
      { key: 'price_list', label: 'Price list', field: 'price_list', format: 'text' },
      { key: 'amount', label: 'Harga', field: 'price_list_rate', format: 'currency' },
      { key: 'valid_from', label: 'Berlaku dari', field: 'valid_from', format: 'date' },
    ],
    filters: [{ key: 'name', label: 'ID', type: 'text' }],
    cards: [{ key: 'count', label: 'Harga item di site', format: 'number', scope: 'site' }],
    has_detail: true,
  },
];

const MOCK_ROWS_BY_MODULE: Record<string, ModuleRow[]> = {
  sales_invoice: [
    {
      name: 'MOCK-SINV-0001',
      posting_date: '2026-11-18',
      customer_name: 'PT Mock Nusantara',
      status: 'Unpaid',
      base_grand_total: 363000,
    },
  ],
  sales_order: [
    {
      name: 'MOCK-SO-0001',
      transaction_date: '2026-11-15',
      customer_name: 'PT Mock Nusantara',
      status: 'To Deliver and Bill',
      base_grand_total: 450000,
    },
  ],
  quotation: [
    {
      name: 'MOCK-QTN-0001',
      transaction_date: '2026-11-10',
      customer_name: 'CV Mock Sejahtera',
      status: 'Open',
      base_grand_total: 250000,
    },
  ],
  delivery_note: [
    {
      name: 'MOCK-DN-0001',
      posting_date: '2026-11-16',
      customer_name: 'PT Mock Nusantara',
      status: 'To Bill',
      base_grand_total: 180000,
    },
  ],
  customer: [
    {
      name: 'MOCK-CUST-001',
      customer_name: 'PT Mock Nusantara',
      disabled: false,
    },
  ],
  item: [
    {
      name: 'MOCK-ITEM-001',
      item_name: 'Produk Contoh A',
      item_group: 'Products',
      disabled: false,
    },
  ],
  item_price: [
    {
      name: 'MOCK-IP-001',
      item_name: 'Produk Contoh A',
      price_list: 'Standard Selling',
      price_list_rate: 150000,
      valid_from: '2026-01-01',
    },
  ],
};

export async function fetchBootstrap(): Promise<BootstrapData> {
  return {
    user: {
      id: 'mock@example.com',
      name: 'Mock Client',
    },
    company: {
      id: 'Mock Company',
      name: 'Mock Company',
      currency: 'IDR',
    },
    agents: [],
    domains: MOCK_DOMAINS,
    modules: MOCK_MODULES,
    csrf_token: 'mock-csrf-token',
  };
}

export async function fetchDomain(key: string): Promise<DomainDetailData> {
  const dom = MOCK_DOMAINS.find((d) => d.key === key) ?? MOCK_DOMAINS[0];
  const isFinance = dom.key === 'finance';
  const isAccounting = dom.key === 'accounting';
  const isPurchasing = dom.key === 'purchasing';
  return {
    domain: dom,
    company: {
      id: 'Mock Company',
      name: 'Mock Company',
      currency: 'IDR',
    },
    cards: isFinance
      ? [
          { key: 'ap_outstanding', label: 'AP outstanding', value: 184293, format: 'currency', currency: 'IDR' },
          { key: 'payment_month', label: 'Pembayaran bulan ini', value: 211854, format: 'currency', currency: 'IDR' },
          { key: 'journal_month', label: 'Jurnal bulan ini', value: 0, format: 'number' },
          { key: 'supplier_active', label: 'Supplier aktif', value: 8, format: 'number' },
        ]
      : isAccounting
        ? [
            { key: 'journal_debit', label: 'Total debit jurnal', value: 0, format: 'currency', currency: 'IDR' },
            { key: 'gl_count', label: 'Entri GL tercatat', value: 0, format: 'number' },
            { key: 'gl_debit', label: 'Total debit', value: 0, format: 'currency', currency: 'IDR' },
            { key: 'gl_credit', label: 'Total kredit', value: 0, format: 'currency', currency: 'IDR' },
          ]
        : isPurchasing
          ? [
              { key: 'po_count', label: 'Order pembelian terbit', value: 0, format: 'number' },
              { key: 'po_total', label: 'Total order pembelian', value: 0, format: 'currency', currency: 'IDR' },
              { key: 'pr_count', label: 'Tanda terima terbit', value: 0, format: 'number' },
              { key: 'pr_total', label: 'Total tanda terima', value: 0, format: 'currency', currency: 'IDR' },
              { key: 'sq_count', label: 'Penawaran supplier terbit', value: 0, format: 'number' },
              { key: 'sq_total', label: 'Total penawaran supplier', value: 0, format: 'currency', currency: 'IDR' },
            ]
          : [
              {
                key: 'revenue_month',
                label: 'Invoice bulan ini',
                value: 363000,
                format: 'currency',
                currency: 'IDR',
                previous_value: 290000,
                delta_percent: 25.17,
                action: {
                  module: 'sales_invoice',
                  preset: 'current_month',
                  filters: { date_from: '2026-11-01', date_to: '2026-11-30' },
                },
              },
              {
                key: 'quotation_conversion',
                label: 'Konversi penawaran',
                value: 66.67,
                format: 'percent',
                previous_value: 50,
                delta_percent: 33.34,
                breakdown: {
                  full_success: 1,
                  partial_success: 1,
                  no_conversion: 1,
                  pending_count: 1,
                  qty_conversion_percent: 75,
                  qty_source: 'sales_order_item',
                },
                action: {
                  module: 'quotation',
                  preset: 'converted_90d',
                  filters: {
                    date_from: '2026-08-27',
                    date_to: '2026-11-24',
                    status: 'Ordered, Partially Ordered',
                  },
                },
              },
              {
                key: 'open_orders',
                label: 'Order terbuka',
                value: 2,
                format: 'number',
                action: {
                  module: 'sales_order',
                  preset: 'open_orders',
                  filters: { status: 'To Deliver and Bill, To Bill, To Deliver, On Hold' },
                },
              },
              {
                key: 'pending_delivery',
                label: 'Pending kirim',
                value: 1,
                format: 'number',
                action: {
                  module: 'sales_order',
                  preset: 'pending_delivery',
                  filters: { status: 'To Deliver and Bill, To Deliver' },
                },
              },
              {
                key: 'pending_billing',
                label: 'Pending tagih',
                value: 1,
                format: 'number',
                action: {
                  module: 'delivery_note',
                  preset: 'pending_billing',
                  filters: { status: 'To Bill' },
                },
              },
              {
                key: 'receivable',
                label: 'Piutang outstanding',
                value: 316000,
                format: 'currency',
                currency: 'IDR',
                action: {
                  module: 'sales_invoice',
                  preset: 'unpaid',
                  filters: { status: 'Unpaid, Overdue, Partly Paid' },
                },
              },
            ],
    modules: isFinance
      ? [
          { key: 'purchase_invoice', label: 'Purchase Invoice', icon: 'file', row_count: 3 },
          { key: 'payment_entry', label: 'Payment Entry', icon: 'wallet', row_count: 2 },
          { key: 'supplier', label: 'Supplier', icon: 'users', row_count: 8 },
        ]
      : isAccounting
        ? [
            { key: 'journal_entry', label: 'Journal Entry', icon: 'file', row_count: 0 },
            { key: 'gl_entry', label: 'GL Entry', icon: 'file', row_count: 0 },
            { key: 'account', label: 'Account', icon: 'folder', row_count: 0 },
            { key: 'company', label: 'Company', icon: 'building', row_count: 0 },
          ]
        : isPurchasing
          ? [
              { key: 'purchase_order', label: 'Purchase Order', icon: 'file', row_count: 0 },
              { key: 'purchase_receipt', label: 'Purchase Receipt', icon: 'file', row_count: 0 },
              { key: 'supplier_quotation', label: 'Supplier Quotation', icon: 'file', row_count: 0 },
            ]
          : [
              { key: 'sales_invoice', label: 'Sales Invoice', icon: 'file', row_count: 5 },
              { key: 'sales_order', label: 'Sales Order', icon: 'cart', row_count: 2 },
              { key: 'quotation', label: 'Quotation', icon: 'file', row_count: 1 },
              { key: 'delivery_note', label: 'Delivery Note', icon: 'file', row_count: 1 },
              { key: 'customer', label: 'Customer', icon: 'users', row_count: 8 },
              { key: 'item', label: 'Item', icon: 'box', row_count: 12 },
              { key: 'item_price', label: 'Item Price', icon: 'folder', row_count: 1 },
            ],
  };
}

const MOCK_COMMAND_ACTIONS: CommandActionItem[] = [
  {
    id: 'quotation_followup:Quotation:MOCK-QTN-0001',
    rule_key: 'quotation_followup',
    rule_label: 'Follow-up Penawaran',
    priority_group: 'daily',
    reference_doctype: 'Quotation',
    reference_name: 'MOCK-QTN-0001',
    customer_name: 'CV Mock Sejahtera',
    amount: 250000,
    timing: '3 hari lagi',
    summary: 'Penawaran MOCK-QTN-0001 mendekati masa berlaku.',
    is_demo: true,
    target: {
      kind: 'document',
      module: 'quotation',
      name: 'MOCK-QTN-0001',
    },
  },
  {
    id: 'pricing_discount_anomaly:Customer:MOCK-CUST-001::MOCK-ITEM-001',
    rule_key: 'pricing_discount_anomaly',
    rule_label: 'Anomali Harga',
    priority_group: 'analytic',
    reference_doctype: 'Customer',
    reference_name: 'MOCK-CUST-001::MOCK-ITEM-001',
    customer_name: 'PT Mock Nusantara',
    amount: 363000,
    timing: 'Minggu ini',
    summary: 'Diskon di atas pola historis untuk PT Mock Nusantara.',
    is_demo: true,
    target: {
      kind: 'module_filter',
      module: 'sales_invoice',
      filters: { party: 'MOCK-CUST-001' },
    },
  },
];

export async function fetchSalesCommandCenter(
  params?: boolean | SalesCommandCenterQuery,
): Promise<SalesCommandCenterData> {
  const query: SalesCommandCenterQuery =
    typeof params === 'boolean' ? { forceRefresh: params } : (params ?? {});
  const group: CommandActionGroup =
    query.group === 'daily' || query.group === 'analytic' || query.group === 'all'
      ? query.group
      : 'all';
  const page = Math.max(1, Math.trunc(query.page ?? 1));
  const pageSize = Math.min(100, Math.max(1, Math.trunc(query.pageSize ?? 20)));
  const daily = MOCK_COMMAND_ACTIONS.filter((a) => a.priority_group === 'daily');
  const analytic = MOCK_COMMAND_ACTIONS.filter((a) => a.priority_group === 'analytic');
  const filtered = group === 'daily' ? daily : group === 'analytic' ? analytic : MOCK_COMMAND_ACTIONS;
  const total = filtered.length;
  const totalPages = total > 0 ? Math.ceil(total / pageSize) : 0;
  const start = (page - 1) * pageSize;

  return {
    company: {
      id: 'Mock Company',
      name: 'Mock Company',
      currency: 'IDR',
    },
    generated_at: '2026-11-24T09:00:00',
    cached: !query.forceRefresh,
    last_proactive_scan_at: '2026-11-24T06:00:00',
    monthly_sales: [
      { month: '2025-12', label: 'Des 25', total: 120000 },
      { month: '2026-01', label: 'Jan 26', total: 180000 },
      { month: '2026-02', label: 'Feb 26', total: 150000 },
      { month: '2026-03', label: 'Mar 26', total: 210000 },
      { month: '2026-04', label: 'Apr 26', total: 195000 },
      { month: '2026-05', label: 'Mei 26', total: 240000 },
      { month: '2026-06', label: 'Jun 26', total: 260000 },
      { month: '2026-07', label: 'Jul 26', total: 230000 },
      { month: '2026-08', label: 'Agu 26', total: 275000 },
      { month: '2026-09', label: 'Sep 26', total: 310000 },
      { month: '2026-10', label: 'Okt 26', total: 290000 },
      { month: '2026-11', label: 'Nov 26', total: 363000 },
    ],
    briefing: {
      headline: '2 temuan Sales perlu perhatian (1 tindakan harian, 1 sinyal analitik).',
      highlights: [
        'Penjualan Nov 26: Rp 363.000 (naik 25.17% dibanding Okt 26).',
        'Prioritas harian: 1 dokumen senilai Rp 250.000.',
        'Sinyal analitik: 1 temuan senilai Rp 363.000.',
      ],
      detector_counts: [
        { rule_key: 'quotation_followup', label: 'Follow-up Penawaran', count: 1, total_value: 250000 },
        { rule_key: 'pricing_discount_anomaly', label: 'Anomali Harga', count: 1, total_value: 363000 },
      ],
      note: 'Pemberitahuan proaktif saja; tidak ada draf yang dibuat otomatis.',
    },
    actions: filtered.slice(start, start + pageSize),
    actions_group: group,
    actions_total: total,
    actions_page: page,
    actions_page_size: pageSize,
    actions_total_pages: totalPages,
    actions_counts: {
      all: MOCK_COMMAND_ACTIONS.length,
      daily: daily.length,
      analytic: analytic.length,
    },
  };
}

export async function fetchDocumentDetail(
  moduleKey: string,
  name: string,
): Promise<DocumentDetailData> {
  const mod = MOCK_MODULES.find((item) => item.key === moduleKey);
  if (!mod || !mod.has_detail) {
    throw new Error('Rincian dokumen tidak tersedia pada modul ini.');
  }
  const hasItems = mod.key !== 'customer' && mod.key !== 'item' && mod.key !== 'item_price';
  return {
    module: mod,
    doctype: mod.doctype,
    name: name || 'MOCK-DOC-0001',
    company: {
      id: 'Mock Company',
      name: 'Mock Company',
      currency: 'IDR',
    },
    fields: [
      { key: 'name', label: 'Nomor', value: name || 'MOCK-DOC-0001', format: 'text' },
      { key: 'date', label: 'Tanggal', value: '2026-11-18', format: 'date' },
      { key: 'customer_name', label: 'Customer', value: 'PT Mock Nusantara', format: 'text' },
      { key: 'status', label: 'Status', value: 'Open', format: 'text' },
      { key: 'base_grand_total', label: 'Total', value: 363000, format: 'currency' },
    ],
    items_columns: hasItems
      ? [
          { key: 'item_code', label: 'Kode Item', field: 'item_code', format: 'text' },
          { key: 'item_name', label: 'Nama Item', field: 'item_name', format: 'text' },
          { key: 'qty', label: 'Qty', field: 'qty', format: 'number' },
          { key: 'base_rate', label: 'Harga', field: 'base_rate', format: 'currency' },
          { key: 'base_amount', label: 'Jumlah', field: 'base_amount', format: 'currency' },
        ]
      : [],
    items: hasItems
      ? [
          {
            item_code: 'MOCK-ITEM-001',
            item_name: 'Produk Contoh A',
            qty: 2,
            base_rate: 181500,
            base_amount: 363000,
          },
        ]
      : [],
  };
}

export async function fetchModule(
  key: string,
  params: { page?: number; pageSize?: number; filters?: ModuleFilters } = {},
): Promise<ModuleDetailData> {
  const mod = MOCK_MODULES.find((item) => item.key === key) ?? MOCK_MODULES[0];
  const rows = MOCK_ROWS_BY_MODULE[mod.key] ?? MOCK_ROWS_BY_MODULE.sales_invoice;
  const page = Math.max(1, params.page ?? 1);
  const pageSize = Math.max(1, params.pageSize ?? 25);
  return {
    module: mod,
    cards: [
      {
        key: 'submitted_count',
        label: 'Dokumen terbit',
        value: rows.length,
        format: 'number',
        scope: 'company',
      },
      {
        key: 'submitted_total',
        label: 'Total nilai',
        value: 363000,
        format: 'currency',
        scope: 'company',
        currency: 'IDR',
      },
    ],
    doctypes: [{ doctype: mod.doctype, label: mod.label, columns: mod.columns }],
    rows,
    pagination: {
      page,
      page_size: pageSize,
      total: rows.length,
      total_pages: 1,
    },
  };
}

export async function fetchList(
  key: string,
  doctype: string,
  params: { page?: number; pageSize?: number; filters?: ModuleFilters } = {},
): Promise<ModuleListData> {
  const mod = MOCK_MODULES.find((item) => item.key === key) ?? MOCK_MODULES[0];
  const rows = MOCK_ROWS_BY_MODULE[mod.key] ?? MOCK_ROWS_BY_MODULE.sales_invoice;
  const page = Math.max(1, params.page ?? 1);
  const pageSize = Math.max(1, params.pageSize ?? 25);
  return {
    module: mod,
    doctype: doctype || mod.doctype,
    rows,
    pagination: {
      page,
      page_size: pageSize,
      total: rows.length,
      total_pages: 1,
    },
  };
}

export async function search(q: string, _limit?: number): Promise<SearchResult[]> {
  if (!q.trim()) return [];
  return [{ kind: 'module', module: MOCK_MODULES[0] }];
}

export async function fetchSettings(): Promise<SettingsData> {
  return {
    profile: {
      name: 'Mock Client',
      persona: 'finance',
      status: 'Active',
    },
    company: {
      id: 'Mock Company',
      name: 'Mock Company',
      currency: 'IDR',
    },
    quota: {
      limit: 100000,
      used: 25000,
      remaining: 75000,
      percent_used: 25,
    },
    reset: {
      at: '2026-10-27T00:00:00',
      at_label: '00:00',
      seconds_remaining: 28800,
      source: 'scheduled',
      scheduler_active: true,
    },
    theme: {
      value: mockThemeValue,
      options: [...ALLOWED_THEMES],
    },
    company_context_persona: mockCompanyPersona,
    proactive_branches: [{ branch: 'sales', label: 'Sales' }],
  };
}

export async function saveTheme(theme: SettingsTheme, _csrfToken: string): Promise<void> {
  mockThemeValue = normalizeTheme(theme);
}

export async function fetchBrandSettings(): Promise<BrandSettingsData> {
  return {
    brand: {
      value: mockBrandValue,
      options: [...ALLOWED_BRANDS],
    },
  };
}

export async function saveBrandSettings(
  brand: SettingsBrand,
  _csrfToken: string,
): Promise<SettingsBrand> {
  mockBrandValue = normalizeBrand(brand);
  return mockBrandValue;
}

export async function fetchConversationSettings(): Promise<ConversationSettingsData> {
  return {
    handoff_mode: {
      value: mockHandoffMode,
      options: ['confirm', 'auto'],
    },
  };
}

export async function saveConversationSettings(
  handoffMode: HandoffMode,
  _csrfToken: string,
): Promise<HandoffMode> {
  mockHandoffMode = handoffMode === 'auto' ? 'auto' : 'confirm';
  return mockHandoffMode;
}

export async function saveCompanyPersona(
  companyContextPersona: string,
  _csrfToken: string,
): Promise<string> {
  mockCompanyPersona = (companyContextPersona || '').trim();
  return mockCompanyPersona;
}

const mockStaffUsers: ClientStaffUser[] = [
  {
    user: 'mock@example.com',
    full_name: 'Mock Client',
    persona: 'finance',
    status: 'Active',
    enabled: true,
    is_channel_receiver: true,
    is_client_owner: true,
    has_logged_in: true,
  },
];

function buildMockStaffPayload(): ClientStaffAndRecipientsData {
  const activeCount = mockStaffUsers.filter((u) => u.enabled && u.status === 'Active').length;
  const maxUsers = 5;
  const explicit = mockStaffUsers
    .filter((u) => u.enabled && u.status === 'Active' && u.is_channel_receiver)
    .map((u) => u.user);
  const owners = mockStaffUsers
    .filter((u) => u.enabled && u.status === 'Active' && u.is_client_owner)
    .map((u) => u.user);
  const effective = explicit.length > 0 ? explicit : owners;
  return {
    users: mockStaffUsers.map((u) => ({ ...u })),
    effective_recipients: effective,
    using_owner_fallback: explicit.length === 0 && effective.length > 0,
    quota: {
      active_users: activeCount,
      max_users: maxUsers,
      remaining_slots: Math.max(0, maxUsers - activeCount),
    },
  };
}

export async function fetchClientStaffAndRecipients(): Promise<ClientStaffAndRecipientsData> {
  return buildMockStaffPayload();
}

export async function setChannelReceiver(
  targetUser: string,
  enabled: boolean,
  _csrfToken: string,
): Promise<ClientStaffAndRecipientsData> {
  const item = mockStaffUsers.find((u) => u.user === targetUser);
  if (item && item.enabled && item.status === 'Active') {
    item.is_channel_receiver = enabled;
  }
  return buildMockStaffPayload();
}

export async function createClientStaff(
  payload: { email: string; full_name: string; persona: string },
  _csrfToken: string,
): Promise<CreateClientStaffResponse> {
  const email = payload.email.trim().toLowerCase();
  mockStaffUsers.push({
    user: email,
    full_name: payload.full_name.trim() || email,
    persona: payload.persona || 'sales',
    status: 'Active',
    enabled: true,
    is_channel_receiver: false,
    is_client_owner: false,
    has_logged_in: false,
  });
  const current = buildMockStaffPayload();
  return {
    ok: true,
    user: email,
    full_name: payload.full_name.trim() || email,
    persona: payload.persona || 'sales',
    invitation_url: `/update-password?key=mock-key-${Date.now()}`,
    quota: current.quota,
    users: current.users,
  };
}

export async function setClientStaffStatus(
  targetUser: string,
  status: 'Active' | 'Suspended',
  _csrfToken: string,
): Promise<ClientStaffAndRecipientsData> {
  const item = mockStaffUsers.find((u) => u.user === targetUser && !u.is_client_owner);
  if (item) {
    item.status = status;
    item.enabled = status === 'Active';
    if (status === 'Suspended') {
      item.is_channel_receiver = false;
    }
  }
  return buildMockStaffPayload();
}

export async function regenerateClientStaffInvite(
  targetUser: string,
  _csrfToken: string,
): Promise<RegenerateStaffInviteResponse> {
  return {
    ok: true,
    user: targetUser,
    invitation_url: `/update-password?key=mock-regen-${Date.now()}`,
  };
}

const MOCK_DETECTOR_SCHEDULES: DetectorSchedule[] = [
  { detector_key: 'quotation_followup', label: 'Follow-up Penawaran', enabled: 1, frequency: 'daily', run_hour: 6, day_of_week: '' },
  { detector_key: 'so_fulfillment', label: 'Monitor Pengiriman SO', enabled: 1, frequency: 'daily', run_hour: 6, day_of_week: '' },
  { detector_key: 'delivered_unbilled', label: 'Surat Jalan Belum Ditagih', enabled: 1, frequency: 'daily', run_hour: 6, day_of_week: '' },
  { detector_key: 'churn_reactivation', label: 'Churn & Reaktivasi', enabled: 1, frequency: 'weekly', run_hour: 7, day_of_week: 'Monday' },
  { detector_key: 'purchase_pattern_reorder', label: 'Pola Pembelian', enabled: 1, frequency: 'weekly', run_hour: 7, day_of_week: 'Monday' },
  { detector_key: 'pricing_discount_anomaly', label: 'Anomali Harga', enabled: 1, frequency: 'daily', run_hour: 8, day_of_week: '' },
  { detector_key: 'intelligent_drafting', label: 'Usulan Draf', enabled: 1, frequency: 'daily', run_hour: 8, day_of_week: '' },
];

export async function fetchDetectorSchedules(): Promise<DetectorSchedulesData> {
  return {
    detectors: MOCK_DETECTOR_SCHEDULES,
    frequencies: ['daily', 'weekly', 'monthly'],
    days: ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'],
  };
}

export async function saveDetectorSchedules(
  _detectors: DetectorSchedule[],
  _csrfToken: string,
): Promise<void> {
  return;
}

export const modulesApi = {
  fetchBootstrap,
  fetchDomain,
  fetchSalesCommandCenter,
  fetchDocumentDetail,
  fetchModule,
  fetchList,
  search,
  fetchSettings,
  fetchBrandSettings,
  saveBrandSettings,
  fetchConversationSettings,
  saveConversationSettings,
  saveTheme,
  saveCompanyPersona,
  fetchClientStaffAndRecipients,
  setChannelReceiver,
  createClientStaff,
  setClientStaffStatus,
  regenerateClientStaffInvite,
  fetchDetectorSchedules,
  saveDetectorSchedules,
} satisfies ModulesApi;
