-- Permisos del rol de solo lectura agent_ro (el rol lo crea scripts/setup_db.py con su clave).
-- Principio I de la constitucion: el agente nunca escribe. Esta es la capa de la base de datos.

revoke all on all tables in schema public from agent_ro;
grant usage on schema public to agent_ro;

-- Tablas de negocio: las puede consultar el SQL generado por el modelo.
grant select on areas, tecnicos, equipos, sensores, lecturas, alarmas, ordenes_mantenimiento to agent_ro;

-- Fragmentos de documentos: solo los lee el modulo de recuperacion.
grant select on doc_chunks to agent_ro;

-- Que el rol vea los operadores de pgvector tambien en Supabase (donde las extensiones viven en "extensions").
alter role agent_ro set search_path = public, extensions;

-- PostgreSQL le da a cualquier rol permiso para crear tablas temporales y objetos grandes. El agente no
-- los necesita. En un servicio administrado puede faltar permiso para revocarlos: se avisa y se sigue,
-- porque la transaccion de solo lectura tambien los impide.
do $$
declare f regprocedure;
begin
    execute format('revoke temporary on database %I from public', current_database());
    for f in select oid::regprocedure from pg_proc
             where pronamespace = 'pg_catalog'::regnamespace
               and proname in ('lo_creat', 'lo_create', 'lo_from_bytea', 'lo_put', 'lo_open', 'lowrite',
                               'lo_truncate', 'lo_truncate64', 'lo_unlink')
    loop
        execute format('revoke execute on function %s from public', f);
    end loop;
exception when insufficient_privilege then
    raise notice 'No se pudieron revocar los permisos por defecto: %', sqlerrm;
end $$;
