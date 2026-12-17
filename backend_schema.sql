-- Esquema equivalente para migrar a PostgreSQL/Supabase.
CREATE TABLE ninos (
  id bigint primary key,
  nombre text not null,
  edad integer not null,
  emoji text not null,
  gustos_descripcion text not null,
  estado text not null default 'disponible' check (estado in ('disponible','apadrinado'))
);
CREATE TABLE regalos (
  id bigint generated always as identity primary key,
  nino_id bigint not null references ninos(id) on delete cascade,
  nombre_regalo text not null,
  apadrinado boolean not null default false,
  padrino_id bigint
);
CREATE TABLE padrinos (
  id bigint generated always as identity primary key,
  nombre text not null,
  telefono text not null,
  redes_sociales text,
  nino_id bigint not null references ninos(id),
  creado_en timestamptz not null default now()
);
