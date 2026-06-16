import routes from './routes';

describe('Chats routes', () => {
  it('defines root and :id ChatLayout (compose uses id=new on the same route)', () => {
    const paths = routes.map((route) => route.path);

    expect(paths).toContain('');
    expect(paths).toContain(':id');
    expect(paths).not.toContain('new');
  });
});
