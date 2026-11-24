import { z } from 'zod';

// docs/API.md POST /api/devices/{device_id}/letters 의 제한과 같게 둔다.
export const SENDER_NAME_MAX_LENGTH = 20;
export const CONTENT_MAX_LENGTH = 200;

export const writeLetterSchema = z.object({
  sender_name: z
    .string()
    .trim()
    .min(1, '보내는 사람 이름을 적어 주세요')
    .max(SENDER_NAME_MAX_LENGTH, `이름은 ${SENDER_NAME_MAX_LENGTH}자까지 쓸 수 있어요`),
  content: z
    .string()
    .trim()
    .min(1, '편지 내용을 적어 주세요')
    .max(CONTENT_MAX_LENGTH, `편지는 ${CONTENT_MAX_LENGTH}자까지 쓸 수 있어요`),
});

export type WriteLetterForm = z.infer<typeof writeLetterSchema>;
