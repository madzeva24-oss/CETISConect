// Se aplica a la base indicada en la URI de mongosh (para demo, usar otra DB).
const database = db;

const schemas = {
  usuarios: {
    bsonType: "object",
    required: ["nombre", "correo", "grupo", "password_hash", "rol", "activo", "created_at"],
    properties: {
      nombre: { bsonType: "string", minLength: 2, maxLength: 60 },
      correo: {
        bsonType: "string",
        pattern: "^[A-Za-z0-9._%+-]+@cetis26\\.edu\\.mx$"
      },
      grupo: { bsonType: "string", minLength: 2, maxLength: 30 },
      semestre: { enum: ["1", "3", "5"] },
      grupo_letra: { enum: ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N"] },
      password_hash: { bsonType: "string", minLength: 1 },
      rol: { enum: ["student", "staff"] },
      activo: { bsonType: "bool" },
      created_at: { bsonType: "date" },
      bio: { bsonType: "string", maxLength: 300 },
      foto: { bsonType: "string" },
      terminos_version: { bsonType: "string" },
      terminos_aceptados_en: { bsonType: "date" },
      email_verificado: { bsonType: "bool" },
      correo_verificado_en: { bsonType: "date" },
      verificacion_estado: { bsonType: "string" },
      verificacion_por: { bsonType: "objectId" },
      cuenta_validada_en: { bsonType: "date" }
    }
  },

  publicaciones: {
    bsonType: "object",
    required: ["contenido", "created_at", "estado", "usuario_id"],
    properties: {
      contenido: { bsonType: "string", minLength: 1, maxLength: 1000 },
      created_at: { bsonType: "date" },
      estado: { enum: ["pending", "published", "rejected", "removed"] },
      usuario_id: { bsonType: "objectId" },
      mood: { enum: ["Reflexivo", "Motivado", "Agradecido", "Con dudas"] }
    }
  },

  reportes: {
    bsonType: "object",
    required: ["motivo", "created_at", "estado", "publicacion_id", "reportante_id"],
    properties: {
      motivo: { bsonType: "string", minLength: 1, maxLength: 300 },
      categoria: { enum: ["Acoso o Falta de Respeto", "Datos Personales Expuestos", "Spam / Contenido No Escolar", "Otro"] },
      created_at: { bsonType: "date" },
      estado: { enum: ["open", "resolved"] },
      publicacion_id: { bsonType: "objectId" },
      reportante_id: { bsonType: "objectId" }
    }
  }
  ,
  mensajes: {
    bsonType: "object",
    required: ["remitente_id", "destinatario_id", "contenido", "estado", "created_at"],
    properties: {
      remitente_id: { bsonType: "objectId" },
      destinatario_id: { bsonType: "objectId" },
      contenido: { bsonType: "string", minLength: 1, maxLength: 1000 },
      estado: { enum: ["pending", "approved", "rejected"] },
      created_at: { bsonType: "date" },
      reviewed_at: { bsonType: "date" }
    }
  },
  notificaciones: {
    bsonType: "object",
    required: ["usuario_id", "titulo", "contenido", "tipo", "leida", "created_at"],
    properties: {
      usuario_id: { bsonType: "objectId" },
      titulo: { bsonType: "string", maxLength: 100 },
      contenido: { bsonType: "string", maxLength: 500 },
      tipo: { bsonType: "string", maxLength: 40 },
      destino: { bsonType: ["string", "null"] },
      leida: { bsonType: "bool" },
      created_at: { bsonType: "date" }
    }
  },
  verificacion_correo: {
    bsonType: "object",
    required: ["usuario_id", "correo", "token_hash", "created_at", "expires_at"],
    properties: {
      usuario_id: { bsonType: "objectId" },
      correo: { bsonType: "string", pattern: "^[A-Za-z0-9._%+-]+@cetis26\\.edu\\.mx$" },
      token_hash: { bsonType: "string", minLength: 64, maxLength: 64 },
      created_at: { bsonType: "date" },
      expires_at: { bsonType: "date" }
    }
  }
};

for (const [nombre, schema] of Object.entries(schemas)) {
  if (!database.getCollectionNames().includes(nombre)) {
    database.createCollection(nombre, {
      validator: { $jsonSchema: schema },
      validationAction: "error"
    });
    print(`Colección creada con validación: ${nombre}`);
  } else {
    const result = database.runCommand({
      collMod: nombre,
      validator: { $jsonSchema: schema },
      validationLevel: "moderate",
      validationAction: "error"
    });
    if (result.ok !== 1) throw new Error(`No se pudo actualizar el validador de ${nombre}.`);
    print(`Validador actualizado en colección existente: ${nombre}`);
  }
}

database.usuarios.createIndex(
  { correo: 1 },
  { unique: true, name: "uq_usuarios_correo" }
);

database.usuarios.createIndex(
  { activo: 1, created_at: -1, _id: -1 },
  { name: "ix_usuarios_activo_fecha_id" }
);

database.usuarios.createIndex(
  { rol: 1, created_at: -1, _id: -1 },
  { name: "ix_usuarios_rol_fecha_id" }
);

database.publicaciones.createIndex(
  { usuario_id: 1, created_at: -1 },
  { name: "ix_publicaciones_usuario_fecha" }
);

database.publicaciones.createIndex(
  { estado: 1, created_at: -1 },
  { name: "ix_publicaciones_estado_fecha" }
);

database.publicaciones.createIndex(
  { estado: 1, created_at: -1, _id: -1 },
  { name: "ix_publicaciones_estado_fecha_id" }
);

database.reportes.createIndex(
  { publicacion_id: 1, reportante_id: 1 },
  {
    unique: true,
    name: "uq_reporte_abierto_por_usuario",
    partialFilterExpression: { estado: "open" }
  }
);

database.mensajes.createIndex(
  { estado: 1, created_at: -1 },
  { name: "ix_mensajes_estado_fecha" }
);
database.mensajes.createIndex(
  { remitente_id: 1, destinatario_id: 1, created_at: -1 },
  { name: "ix_mensajes_conversacion" }
);
database.notificaciones.createIndex(
  { usuario_id: 1, leida: 1, created_at: -1 },
  { name: "ix_notificaciones_usuario" }
);
database.verificacion_correo.createIndex(
  { token_hash: 1 },
  { unique: true, name: "uq_verificacion_token" }
);
database.verificacion_correo.createIndex(
  { expires_at: 1 },
  { expireAfterSeconds: 0, name: "ttl_verificacion_expira" }
);

database.reportes.createIndex(
  { estado: 1, created_at: -1 },
  { name: "ix_reportes_estado_fecha" }
);

print("Validaciones e índices listos.");
