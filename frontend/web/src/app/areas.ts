export type AreaKey = 'student' | 'teacher' | 'institute' | 'admin';

export interface Area {
  key: AreaKey;
  label: string;
  basePath: `/${string}`;
  description: string;
}

export const AREAS: readonly Area[] = [
  { key: 'student', label: 'Student', basePath: '/student', description: 'Enrollments, lectures, classes and progress.' },
  { key: 'teacher', label: 'Teacher', basePath: '/teacher', description: 'Assigned batches, sessions and assignments.' },
  { key: 'institute', label: 'Institute', basePath: '/institute', description: 'Organization, staff, programs and billing.' },
  { key: 'admin', label: 'Platform admin', basePath: '/admin', description: 'Platform administration and verification.' },
];
