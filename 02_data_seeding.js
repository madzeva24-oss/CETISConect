// Se aplica a la base indicada en la URI de mongosh (para demo, usar otra DB).
const database = db;

database.usuarios.insertMany([
  {
    _id: ObjectId("650000000000000000000001"),
    nombre: "Ana López",
    correo: "ana.lopez@cetis26.edu.mx",
    grupo: "4AM",
    password_hash: "hash_ficticio_solo_para_prueba_01",
    rol: "student",
    activo: true,
    created_at: ISODate("2026-10-01T09:00:00Z")
  },
  {
    _id: ObjectId("650000000000000000000002"),
    nombre: "Luis García",
    correo: "luis.garcia@cetis26.edu.mx",
    grupo: "4AM",
    password_hash: "hash_ficticio_solo_para_prueba_02",
    rol: "student",
    activo: true,
    created_at: ISODate("2026-10-02T10:15:00Z")
  },
  {
    _id: ObjectId("650000000000000000000003"),
    nombre: "Marta Ruiz",
    correo: "marta.ruiz@cetis26.edu.mx",
    grupo: "6BM",
    password_hash: "hash_ficticio_solo_para_prueba_03",
    rol: "student",
    activo: true,
    created_at: ISODate("2026-10-03T08:30:00Z")
  },
  {
    _id: ObjectId("650000000000000000000004"),
    nombre: "Diego Torres",
    correo: "diego.torres@cetis26.edu.mx",
    grupo: "6BM",
    password_hash: "hash_ficticio_solo_para_prueba_04",
    rol: "student",
    activo: true,
    created_at: ISODate("2026-10-04T11:45:00Z")
  },
  {
    _id: ObjectId("650000000000000000000005"),
    nombre: "Sofía Hernández",
    correo: "sofia.hernandez@cetis26.edu.mx",
    grupo: "Institución",
    password_hash: "hash_ficticio_solo_para_prueba_05",
    rol: "staff",
    activo: true,
    created_at: ISODate("2026-10-05T07:20:00Z")
  }
]);

database.publicaciones.insertMany([
  {
    _id: ObjectId("660000000000000000000001"),
    contenido: "¿Alguien tiene los apuntes de matemáticas de hoy?",
    created_at: ISODate("2026-10-10T14:00:00Z"),
    estado: "published",
    usuario_id: ObjectId("650000000000000000000001")
  },
  {
    _id: ObjectId("660000000000000000000002"),
    contenido: "Recuerden que mañana se entrega el proyecto de electrónica.",
    created_at: ISODate("2026-10-11T12:30:00Z"),
    estado: "published",
    usuario_id: ObjectId("650000000000000000000002")
  },
  {
    _id: ObjectId("660000000000000000000003"),
    contenido: "El club de programación se reúne en el laboratorio después de clases.",
    created_at: ISODate("2026-10-12T16:10:00Z"),
    estado: "published",
    usuario_id: ObjectId("650000000000000000000003")
  },
  {
    _id: ObjectId("660000000000000000000004"),
    contenido: "Se encontró una mochila en la biblioteca. Entregarla en Control Educativo.",
    created_at: ISODate("2026-10-13T13:05:00Z"),
    estado: "published",
    usuario_id: ObjectId("650000000000000000000004")
  },
  {
    _id: ObjectId("660000000000000000000005"),
    contenido: "Aviso: el viernes habrá actividades deportivas en la cancha.",
    created_at: ISODate("2026-10-14T09:25:00Z"),
    estado: "removed",
    usuario_id: ObjectId("650000000000000000000005")
  }
]);

database.reportes.insertMany([
  {
    _id: ObjectId("670000000000000000000001"),
    categoria: "Datos Personales Expuestos",
    motivo: "La publicación contiene información personal de otro estudiante.",
    created_at: ISODate("2026-10-15T08:00:00Z"),
    estado: "open",
    publicacion_id: ObjectId("660000000000000000000001"),
    reportante_id: ObjectId("650000000000000000000002")
  },
  {
    _id: ObjectId("670000000000000000000002"),
    categoria: "Acoso o Falta de Respeto",
    motivo: "El mensaje incluye lenguaje ofensivo para otros compañeros.",
    created_at: ISODate("2026-10-15T09:10:00Z"),
    estado: "open",
    publicacion_id: ObjectId("660000000000000000000002"),
    reportante_id: ObjectId("650000000000000000000003")
  },
  {
    _id: ObjectId("670000000000000000000003"),
    categoria: "Spam / Contenido No Escolar",
    motivo: "La publicación parece ser spam y no corresponde al grupo.",
    created_at: ISODate("2026-10-15T10:20:00Z"),
    estado: "resolved",
    publicacion_id: ObjectId("660000000000000000000003"),
    reportante_id: ObjectId("650000000000000000000004")
  },
  {
    _id: ObjectId("670000000000000000000004"),
    categoria: "Datos Personales Expuestos",
    motivo: "Se compartió una imagen sin autorización de la persona.",
    created_at: ISODate("2026-10-15T11:30:00Z"),
    estado: "open",
    publicacion_id: ObjectId("660000000000000000000004"),
    reportante_id: ObjectId("650000000000000000000001")
  },
  {
    _id: ObjectId("670000000000000000000005"),
    categoria: "Otro",
    motivo: "El contenido no cumple las reglas de convivencia escolar.",
    created_at: ISODate("2026-10-15T12:40:00Z"),
    estado: "resolved",
    publicacion_id: ObjectId("660000000000000000000005"),
    reportante_id: ObjectId("650000000000000000000002")
  }
]);

print("Datos de prueba insertados correctamente.");
