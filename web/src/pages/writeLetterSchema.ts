import { z } from 'zod';

// docs/API.md POST /api/devices/{device_id}/letters 의 제한과 같게 둔다.
// 보내는 사람 이름은 받지 않는다. 서버가 로그인한 구글 계정 이름을 쓴다.
export const CONTENT_MAX_LENGTH = 200;

export const writeLetterSchema = z.object({
  content: z
    .string()
    .trim()
    .min(1, '편지 내용을 적어 주세요')
    .max(CONTENT_MAX_LENGTH, `편지는 ${CONTENT_MAX_LENGTH}자까지 쓸 수 있어요`),
});

export type WriteLetterForm = z.infer<typeof writeLetterSchema>;
