import { User, UserCreationAttributes } from '../models';

export const userRepository = {
  findById(id: string) {
    return User.findByPk(id);
  },

  findByEmail(email: string) {
    return User.findOne({ where: { email: email.toLowerCase().trim() } });
  },

  create(data: UserCreationAttributes) {
    return User.create({
      ...data,
      email: data.email.toLowerCase().trim(),
    });
  },

  async updateProfile(
    id: string,
    updates: Partial<Pick<User, 'fullName' | 'phone' | 'preferredLocation' | 'timezone'>>
  ) {
    const user = await User.findByPk(id);
    if (!user) return null;
    await user.update(updates);
    return user;
  },
};

