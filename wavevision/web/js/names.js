const NAMES = {
  movimiento: 'Movimiento', reposo: 'Reposo', vacia: 'Vacía', persona_quieta: 'Persona quieta', puerta_1: 'Puerta 1', puerta_2: 'Puerta 2',
  puerta_3: 'Puerta 3', centro: 'Centro', entrada: 'Entrada', salida: 'Salida', lenta: 'Lenta', normal: 'Normal', rapida: 'Rápida',
  de_pie: 'De pie', tumbado: 'Tumbado', tumbarse: 'Tumbarse', sentarse_levantarse: 'Sentarse', caminar_lento: 'Andar despacio',
  caminar_rapido: 'Andar deprisa', una: 'Una', dos: 'Dos', tres: 'Tres', una_y_quieta: 'Una y otra quieta',
};
export const nameOf = (id, room) => room?.zones.find((z) => z.id === id)?.name || NAMES[id] || String(id).replaceAll('_', ' ');

const FEATURES = {
  desv: 'variación', salto_medio: 'salto medio', salto_max: 'salto máximo', rango: 'rango', mad: 'desviación mediana', iqr: 'rango intercuartil',
  media: 'nivel medio', mediana: 'nivel mediano', cambios: 'frecuencia de cambios', pendiente: 'tendencia', entropia: 'entropía',
  enlace_media: 'velocidad de enlace', enlace_desv: 'variación del enlace', rtt_mediana: 'latencia', rtt_mad: 'variación de latencia',
};
export const featureName = (f) => {
  const [rx, key] = f.includes('.') ? f.split('.') : [null, f];
  return (FEATURES[key] || key) + (rx ? ` (${rx})` : '');
};
