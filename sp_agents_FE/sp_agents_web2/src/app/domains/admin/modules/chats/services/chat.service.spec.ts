import { HttpClient } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { of } from 'rxjs';
import { firstValueFrom } from 'rxjs';
import { ChatService } from './chat.service';

describe('ChatService', () => {
  let service: ChatService;
  let httpSpy: {
    get: ReturnType<typeof vi.fn>;
    post: ReturnType<typeof vi.fn>;
    delete: ReturnType<typeof vi.fn>;
    patch: ReturnType<typeof vi.fn>;
  };

  beforeEach(() => {
    httpSpy = {
      get: vi.fn(),
      post: vi.fn(),
      delete: vi.fn(),
      patch: vi.fn(),
    };
    TestBed.configureTestingModule({
      providers: [{ provide: HttpClient, useValue: httpSpy }],
    });
    service = TestBed.inject(ChatService);
  });

  it('getAgents() calls GET /chat/agents', async () => {
    const agents = [{ id: 'seo_brief', name: 'SEO Brief', description: '' }];
    httpSpy.get.mockReturnValue(of(agents));

    const result = await firstValueFrom(service.getAgents());
    expect(result[0]?.id).toBe('seo_brief');
    expect(result[0]?.name).toBe('SEO Brief');
    expect(httpSpy.get).toHaveBeenCalledWith(expect.stringContaining('/chat/agents'));
  });

  it('createConversation() maps snake_case to camelCase', async () => {
    const raw = { id: 'c1', title: 'New conversation', created_at: '2026-01-01', updated_at: '2026-01-01' };
    httpSpy.post.mockReturnValue(of(raw));

    const result = await firstValueFrom(service.createConversation());
    expect(result.id).toBe('c1');
    expect(result.createdAt).toBe('2026-01-01');
    expect(result.updatedAt).toBe('2026-01-01');
  });

  it('getMessages() maps snake_case to camelCase', async () => {
    const raw = [{
      id: 'm1', conversation_id: 'c1', role: 'user',
      content: 'hi', agent_id: null, created_at: '2026-01-01',
    }];
    httpSpy.get.mockReturnValue(of(raw));

    const msgs = await firstValueFrom(service.getMessages('c1'));
    expect(msgs[0].conversationId).toBe('c1');
    expect(msgs[0].agentId).toBeNull();
  });

  it('deleteConversation() calls DELETE /chat/conversations/:id', async () => {
    httpSpy.delete.mockReturnValue(of(null));

    await firstValueFrom(service.deleteConversation('c1'));
    expect(httpSpy.delete).toHaveBeenCalledWith(expect.stringContaining('/chat/conversations/c1'));
  });
});
