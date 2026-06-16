export interface ClientIntegrations {
  asana_project_id?: string;
  google_ads_customer_id?: string;
  gsc_site_url?: string;
  gbp_location_id?: string;
  semrush_project_id?: string;
  callrail_account_id?: string;
  google_drive_folder_id?: string;
  google_calendar_id?: string;
  canva_brand_kit_id?: string;
}

export type ClientStatus = 'active' | 'at-risk' | 'churned';

export interface Client {
  id: string;
  name: string;
  slug: string;
  industry?: string;
  status: ClientStatus;
  accountManager?: string;
  contractValue?: number;
  discordChannelId?: string;
  integrations: ClientIntegrations;
  createdAt?: string;
}
