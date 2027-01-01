import { z } from 'zod'
import { avoidZoneSchema } from './avoidZone'

export const transportModeSchema = z.enum(['car', 'motorcycle', 'bike'])
export const tripThemeSchema = z.enum([
  'forest',
  'countryside',
  'big_cities',
  'small_towns',
  'villages',
  'sea',
  'mountains',
  'heritage',
  'lakes_rivers',
])

export const placePointSchema = z.object({
  label: z.string().trim().min(1, 'Lieu requis.'),
  latitude: z.number().min(-90).max(90),
  longitude: z.number().min(-180).max(180),
})

export const generateTripSchema = z
  .object({
    transport_mode: transportModeSchema,
    car_capacity: z.number().int().min(1).max(9).optional().nullable(),
    start: placePointSchema,
    end: placePointSchema,
    max_distance_km: z.coerce
      .number()
      .min(5, 'Minimum 5 km.')
      .max(1000, 'Maximum 1000 km.')
      .nullable()
      .optional(),
    max_duration_minutes: z.coerce
      .number()
      .min(15, 'Minimum 15 min.')
      .max(1440, 'Maximum 24 h.')
      .nullable()
      .optional(),
    scheduled_end_at: z.string().optional().nullable(),
    avoid_zones: z.array(avoidZoneSchema).optional(),
    themes: z.array(tripThemeSchema).max(4, 'Maximum 4 thèmes.').optional(),
    avoid_highways: z.boolean().optional(),
    avoid_tolls: z.boolean().optional(),
    custom_stops: z.array(placePointSchema).max(5, 'Maximum 5 points de passage.').optional(),
  })
  .refine((data) => data.max_distance_km != null || data.max_duration_minutes != null, {
    message: 'Activez au moins une limite : distance maximale ou temps maximum.',
  })

export const updateTripSchema = z.object({
  title: z.string().trim().min(2, 'Minimum 2 caractères.').max(180, 'Maximum 180 caractères.').optional(),
  transport_mode: transportModeSchema.optional(),
  car_capacity: z.number().int().min(1).max(9).optional().nullable(),
  avoid_highways: z.boolean().optional(),
  avoid_tolls: z.boolean().optional(),
})
