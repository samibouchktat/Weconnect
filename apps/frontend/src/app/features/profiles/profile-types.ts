export const DATA_TYPES = ['NUMBER', 'INTEGER', 'BOOLEAN', 'STRING', 'LOCATION'] as const;
export type DataType = typeof DATA_TYPES[number];
export type Visibility = 'PUBLIC' | 'PRIVATE';

export interface ValueConstraints {
  minimum?: number | null;
  maximum?: number | null;
  min_length?: number | null;
  max_length?: number | null;
  choices?: string[];
}

export interface TypedValue {
  key: string;
  label: string;
  data_type: DataType;
  constraints: ValueConstraints;
}

export interface TelemetryDefinition extends TypedValue {
  unit: string | null;
}

export interface CommandParameter extends TypedValue {
  required: boolean;
}

export interface CommandDefinition {
  key: string;
  label: string;
  description: string;
  parameters: CommandParameter[];
}

export interface ProfileRevision {
  name: string;
  description: string;
  telemetry: TelemetryDefinition[];
  commands: CommandDefinition[];
}

export interface Profile extends ProfileRevision {
  id: string;
  family_id: string;
  owner_id: string | null;
  version: number;
  visibility: Visibility;
  archived_at: string | null;
  created_at: string;
}

export type ProfileEdit =
  | { mode: 'create' }
  | { mode: 'metadata' | 'version'; profile: Profile };

export const PROFILES = '/api/v1/device-profiles';
