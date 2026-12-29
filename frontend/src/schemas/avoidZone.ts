import { z } from 'zod'

export const avoidReasonSchema = z.enum(['danger', 'roadworks', 'weather', 'traffic', 'other'])

export const polygonGeoJsonSchema = z.object({
  type: z.literal('Polygon'),
  coordinates: z
    .array(z.array(z.array(z.number()).min(2).max(3)).min(4))
    .min(1),
})

export const avoidZoneSchema = z.object({
  label: z.string().trim().max(150, 'Maximum 150 caractères.').optional().nullable(),
  reason_category: avoidReasonSchema.default('other'),
  reason_details: z.string().trim().max(500, 'Maximum 500 caractères.').optional().nullable(),
  polygon_geojson: polygonGeoJsonSchema,
})
